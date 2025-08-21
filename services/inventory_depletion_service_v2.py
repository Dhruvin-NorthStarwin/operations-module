"""
Updated Inventory Depletion Service with SQLAlchemy Integration

This service handles the core business logic for inventory depletion:
1. Raw materials are depleted when prep items are produced
2. Prep items are depleted when orders are placed (not the raw materials used to make them)
3. Raw materials used directly in menu items are also depleted during orders
4. Prevents double-depletion of raw materials
"""

from datetime import datetime
from decimal import Decimal
from typing import List, Dict, Optional, Tuple, Any
from sqlalchemy.orm import Session
from sqlalchemy import and_, desc
import logging
import uuid

# Import database models
import sys
import os
sys.path.append(os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))))

from database.database import get_db_session
from database.models import (
    RawMaterial, PrepItem, PrepItemRecipe, PrepItemStockMovement,
    RawMaterialStockMovement, Order, OrderItem, MenuItem, MenuItemRecipe,
    InventoryAlert
)

logger = logging.getLogger(__name__)

class InventoryDepletionService:
    """
    Enhanced service to handle inventory depletion logic with SQLAlchemy integration.
    """
    
    def __init__(self, session: Optional[Session] = None):
        self.session = session
        self._use_context_manager = session is None
    
    def _get_session(self):
        """Get database session - either provided or create new one"""
        if self.session:
            return self.session
        return get_db_session()
    
    def process_prep_item_production(
        self, 
        prep_item_id: int, 
        quantity_produced: Decimal, 
        employee_id: int, 
        location_id: int = 1,
        notes: Optional[str] = None
    ) -> Dict[str, Any]:
        """
        Process prep item production and deplete raw materials.
        
        Args:
            prep_item_id: ID of the prep item being produced
            quantity_produced: Quantity being produced
            employee_id: ID of employee doing the production
            location_id: Location where production is happening
            notes: Optional production notes
            
        Returns:
            Dictionary with production results and costs
        """
        
        if self._use_context_manager:
            with self._get_session() as session:
                return self._process_prep_item_production_impl(
                    session, prep_item_id, quantity_produced, employee_id, location_id, notes
                )
        else:
            return self._process_prep_item_production_impl(
                self.session, prep_item_id, quantity_produced, employee_id, location_id, notes
            )
    
    def _process_prep_item_production_impl(
        self, 
        session: Session,
        prep_item_id: int, 
        quantity_produced: Decimal, 
        employee_id: int, 
        location_id: int,
        notes: Optional[str]
    ) -> Dict[str, Any]:
        """Internal implementation of prep item production"""
        
        try:
            # Get prep item details
            prep_item = session.query(PrepItem).filter(PrepItem.id == prep_item_id).first()
            if not prep_item:
                raise ValueError(f"Prep item with ID {prep_item_id} not found")
            
            if not prep_item.is_active:
                raise ValueError(f"Prep item {prep_item.prep_item_name} is not active")
            
            # Get recipe for this prep item
            recipe_items = session.query(PrepItemRecipe).filter(
                PrepItemRecipe.prep_item_id == prep_item_id
            ).all()
            
            if not recipe_items:
                raise ValueError(f"No recipe found for prep item {prep_item.prep_item_name}")
            
            # Calculate how many batches we're making
            batches = quantity_produced / prep_item.yield_quantity
            
            total_cost = Decimal('0.0')
            raw_material_depletions = []
            
            # Process each ingredient in the recipe
            for recipe_item in recipe_items:
                raw_material = session.query(RawMaterial).filter(
                    RawMaterial.id == recipe_item.raw_material_id
                ).first()
                
                if not raw_material:
                    logger.warning(f"Raw material {recipe_item.raw_material_id} not found")
                    continue
                
                # Calculate required quantity including waste
                required_quantity = recipe_item.quantity_required * batches
                waste_quantity = required_quantity * (recipe_item.waste_percentage / 100)
                total_required = required_quantity + waste_quantity
                
                # Check if we have enough stock
                if raw_material.current_stock < total_required:
                    raise ValueError(
                        f"Insufficient stock for {raw_material.material_name}. "
                        f"Required: {total_required} {recipe_item.unit}, "
                        f"Available: {raw_material.current_stock} {raw_material.base_unit}"
                    )
                
                # Calculate cost for this ingredient
                ingredient_cost = total_required * raw_material.cost_per_unit
                total_cost += ingredient_cost
                
                # Store depletion info for later processing
                raw_material_depletions.append({
                    'raw_material': raw_material,
                    'quantity_used': total_required,
                    'cost': ingredient_cost,
                    'recipe_item': recipe_item
                })
            
            # Generate batch number
            batch_number = f"BATCH_{datetime.now().strftime('%Y%m%d_%H%M%S')}_{prep_item_id}"
            
            # Now process all depletions (after validation)
            for depletion in raw_material_depletions:
                raw_material = depletion['raw_material']
                quantity_used = depletion['quantity_used']
                
                # Store previous stock for audit
                previous_stock = raw_material.current_stock
                
                # Update raw material stock
                raw_material.current_stock -= quantity_used
                raw_material.updated_at = datetime.now()
                
                # Log raw material stock movement
                stock_movement = RawMaterialStockMovement(
                    raw_material_id=raw_material.id,
                    movement_type='production_use',
                    quantity_change=-quantity_used,
                    previous_stock=previous_stock,
                    new_stock=raw_material.current_stock,
                    employee_id=employee_id,
                    location_id=location_id,
                    prep_item_id=prep_item_id,
                    notes=f"Used in production of {prep_item.prep_item_name}",
                    cost_impact=depletion['cost']
                )
                session.add(stock_movement)
                
                # Check for low stock alerts
                if raw_material.current_stock <= raw_material.minimum_stock:
                    self._create_stock_alert(
                        session, 'raw_material', raw_material.id, 
                        raw_material.material_name, raw_material.current_stock, 
                        raw_material.minimum_stock
                    )
            
            # Update prep item stock
            previous_prep_stock = prep_item.current_stock
            prep_item.current_stock += quantity_produced
            prep_item.updated_at = datetime.now()
            
            # Log prep item stock movement
            prep_stock_movement = PrepItemStockMovement(
                prep_item_id=prep_item.id,
                movement_type='production',
                quantity_change=quantity_produced,
                previous_stock=previous_prep_stock,
                new_stock=prep_item.current_stock,
                batch_number=batch_number,
                employee_id=employee_id,
                location_id=location_id,
                notes=notes or f"Production of {quantity_produced} {prep_item.yield_unit}",
                cost_impact=total_cost
            )
            session.add(prep_stock_movement)
            
            session.commit()
            
            logger.info(
                f"Successfully produced {quantity_produced} {prep_item.yield_unit} of "
                f"{prep_item.prep_item_name}. Total cost: ${total_cost:.2f}"
            )
            
            return {
                'success': True,
                'prep_item_id': prep_item_id,
                'prep_item_name': prep_item.prep_item_name,
                'quantity_produced': float(quantity_produced),
                'unit': prep_item.yield_unit,
                'batch_number': batch_number,
                'total_cost': float(total_cost),
                'raw_materials_used': [
                    {
                        'material_name': dep['raw_material'].material_name,
                        'quantity_used': float(dep['quantity_used']),
                        'unit': dep['recipe_item'].unit,
                        'cost': float(dep['cost'])
                    }
                    for dep in raw_material_depletions
                ],
                'new_prep_item_stock': float(prep_item.current_stock)
            }
            
        except Exception as e:
            session.rollback()
            logger.error(f"Error in prep item production: {str(e)}")
            raise
    
    def process_order_depletion(
        self, 
        order_items: List[Dict[str, Any]], 
        employee_id: int, 
        location_id: int = 1,
        order_id: Optional[int] = None
    ) -> Dict[str, Any]:
        """
        Process order and deplete appropriate inventory.
        
        Logic:
        - For menu items using prep items: deplete prep items only
        - For menu items using raw materials directly: deplete raw materials
        - Never double-deplete raw materials
        """
        
        if self._use_context_manager:
            with self._get_session() as session:
                return self._process_order_depletion_impl(
                    session, order_items, employee_id, location_id, order_id
                )
        else:
            return self._process_order_depletion_impl(
                self.session, order_items, employee_id, location_id, order_id
            )
    
    def _process_order_depletion_impl(
        self,
        session: Session,
        order_items: List[Dict[str, Any]], 
        employee_id: int, 
        location_id: int,
        order_id: Optional[int]
    ) -> Dict[str, Any]:
        """Internal implementation of order processing"""
        
        try:
            total_order_cost = Decimal('0.0')
            depletion_summary = {
                'prep_items_depleted': [],
                'raw_materials_depleted': [],
                'alerts_generated': []
            }
            
            for item in order_items:
                menu_item_id = item.get('menu_item_id')
                quantity = Decimal(str(item.get('quantity', 1)))
                
                if not menu_item_id:
                    continue
                
                # Get menu item and its recipe
                menu_item = session.query(MenuItem).filter(MenuItem.id == menu_item_id).first()
                if not menu_item:
                    logger.warning(f"Menu item {menu_item_id} not found")
                    continue
                
                recipe_items = session.query(MenuItemRecipe).filter(
                    MenuItemRecipe.menu_item_id == menu_item_id
                ).all()
                
                for recipe_item in recipe_items:
                    required_quantity = recipe_item.quantity_required * quantity
                    
                    if recipe_item.ingredient_type == 'prep_item':
                        # Deplete prep item
                        prep_item = session.query(PrepItem).filter(
                            PrepItem.id == recipe_item.ingredient_id
                        ).first()
                        
                        if prep_item and prep_item.current_stock >= required_quantity:
                            previous_stock = prep_item.current_stock
                            prep_item.current_stock -= required_quantity
                            prep_item.updated_at = datetime.now()
                            
                            # Log prep item depletion
                            stock_movement = PrepItemStockMovement(
                                prep_item_id=prep_item.id,
                                movement_type='consumption',
                                quantity_change=-required_quantity,
                                previous_stock=previous_stock,
                                new_stock=prep_item.current_stock,
                                employee_id=employee_id,
                                location_id=location_id,
                                order_id=order_id,
                                notes=f"Used in order for {menu_item.item_name}"
                            )
                            session.add(stock_movement)
                            
                            depletion_summary['prep_items_depleted'].append({
                                'item_name': prep_item.prep_item_name,
                                'quantity_used': float(required_quantity),
                                'unit': recipe_item.unit
                            })
                            
                            # Check for low stock
                            if prep_item.current_stock <= (prep_item.minimum_stock_level or 5):
                                alert = self._create_stock_alert(
                                    session, 'prep_item', prep_item.id,
                                    prep_item.prep_item_name, prep_item.current_stock,
                                    prep_item.minimum_stock_level or 5
                                )
                                if alert:
                                    depletion_summary['alerts_generated'].append(alert)
                    
                    elif recipe_item.ingredient_type == 'raw_material':
                        # Deplete raw material directly
                        raw_material = session.query(RawMaterial).filter(
                            RawMaterial.id == recipe_item.ingredient_id
                        ).first()
                        
                        if raw_material and raw_material.current_stock >= required_quantity:
                            previous_stock = raw_material.current_stock
                            raw_material.current_stock -= required_quantity
                            raw_material.updated_at = datetime.now()
                            
                            cost_impact = required_quantity * raw_material.cost_per_unit
                            total_order_cost += cost_impact
                            
                            # Log raw material depletion
                            stock_movement = RawMaterialStockMovement(
                                raw_material_id=raw_material.id,
                                movement_type='order_use',
                                quantity_change=-required_quantity,
                                previous_stock=previous_stock,
                                new_stock=raw_material.current_stock,
                                employee_id=employee_id,
                                location_id=location_id,
                                order_id=order_id,
                                notes=f"Used directly in order for {menu_item.item_name}",
                                cost_impact=cost_impact
                            )
                            session.add(stock_movement)
                            
                            depletion_summary['raw_materials_depleted'].append({
                                'material_name': raw_material.material_name,
                                'quantity_used': float(required_quantity),
                                'unit': recipe_item.unit,
                                'cost': float(cost_impact)
                            })
                            
                            # Check for low stock
                            if raw_material.current_stock <= raw_material.minimum_stock:
                                alert = self._create_stock_alert(
                                    session, 'raw_material', raw_material.id,
                                    raw_material.material_name, raw_material.current_stock,
                                    raw_material.minimum_stock
                                )
                                if alert:
                                    depletion_summary['alerts_generated'].append(alert)
            
            session.commit()
            
            return {
                'success': True,
                'total_cost': float(total_order_cost),
                'depletion_summary': depletion_summary
            }
            
        except Exception as e:
            session.rollback()
            logger.error(f"Error in order processing: {str(e)}")
            raise
    
    def simulate_order_impact(self, order_items: List[Dict[str, Any]]) -> Dict[str, Any]:
        """
        Simulate order impact without actually depleting inventory.
        """
        
        if self._use_context_manager:
            with self._get_session() as session:
                return self._simulate_order_impact_impl(session, order_items)
        else:
            return self._simulate_order_impact_impl(self.session, order_items)
    
    def _simulate_order_impact_impl(self, session: Session, order_items: List[Dict[str, Any]]) -> Dict[str, Any]:
        """Internal implementation of order simulation"""
        
        simulation_result = {
            'can_fulfill': True,
            'prep_items_needed': [],
            'raw_materials_needed': [],
            'insufficient_items': [],
            'total_estimated_cost': 0.0
        }
        
        total_cost = Decimal('0.0')
        
        for item in order_items:
            menu_item_id = item.get('menu_item_id')
            quantity = Decimal(str(item.get('quantity', 1)))
            
            if not menu_item_id:
                continue
            
            menu_item = session.query(MenuItem).filter(MenuItem.id == menu_item_id).first()
            if not menu_item:
                continue
            
            recipe_items = session.query(MenuItemRecipe).filter(
                MenuItemRecipe.menu_item_id == menu_item_id
            ).all()
            
            for recipe_item in recipe_items:
                required_quantity = recipe_item.quantity_required * quantity
                
                if recipe_item.ingredient_type == 'prep_item':
                    prep_item = session.query(PrepItem).filter(
                        PrepItem.id == recipe_item.ingredient_id
                    ).first()
                    
                    if prep_item:
                        simulation_result['prep_items_needed'].append({
                            'item_name': prep_item.prep_item_name,
                            'required': float(required_quantity),
                            'available': float(prep_item.current_stock),
                            'unit': recipe_item.unit,
                            'sufficient': prep_item.current_stock >= required_quantity
                        })
                        
                        if prep_item.current_stock < required_quantity:
                            simulation_result['can_fulfill'] = False
                            simulation_result['insufficient_items'].append({
                                'type': 'prep_item',
                                'name': prep_item.prep_item_name,
                                'required': float(required_quantity),
                                'available': float(prep_item.current_stock),
                                'shortage': float(required_quantity - prep_item.current_stock)
                            })
                
                elif recipe_item.ingredient_type == 'raw_material':
                    raw_material = session.query(RawMaterial).filter(
                        RawMaterial.id == recipe_item.ingredient_id
                    ).first()
                    
                    if raw_material:
                        cost = required_quantity * raw_material.cost_per_unit
                        total_cost += cost
                        
                        simulation_result['raw_materials_needed'].append({
                            'material_name': raw_material.material_name,
                            'required': float(required_quantity),
                            'available': float(raw_material.current_stock),
                            'unit': recipe_item.unit,
                            'cost': float(cost),
                            'sufficient': raw_material.current_stock >= required_quantity
                        })
                        
                        if raw_material.current_stock < required_quantity:
                            simulation_result['can_fulfill'] = False
                            simulation_result['insufficient_items'].append({
                                'type': 'raw_material',
                                'name': raw_material.material_name,
                                'required': float(required_quantity),
                                'available': float(raw_material.current_stock),
                                'shortage': float(required_quantity - raw_material.current_stock)
                            })
        
        simulation_result['total_estimated_cost'] = float(total_cost)
        return simulation_result
    
    def _create_stock_alert(
        self, 
        session: Session, 
        item_type: str, 
        item_id: int, 
        item_name: str, 
        current_stock: Decimal, 
        minimum_stock: Decimal
    ) -> Optional[Dict[str, Any]]:
        """Create stock alert if needed"""
        
        # Check if alert already exists for this item
        existing_alert = session.query(InventoryAlert).filter(
            and_(
                InventoryAlert.item_type == item_type,
                InventoryAlert.item_id == item_id,
                InventoryAlert.is_resolved == False
            )
        ).first()
        
        if existing_alert:
            return None  # Alert already exists
        
        # Determine alert type and severity
        if current_stock <= 0:
            alert_type = 'out_of_stock'
            severity = 'critical'
            message = f"{item_name} is out of stock"
        elif current_stock <= minimum_stock:
            alert_type = 'low_stock'
            severity = 'warning' if current_stock > minimum_stock * 0.5 else 'critical'
            message = f"{item_name} is below minimum stock level ({current_stock} < {minimum_stock})"
        else:
            return None  # No alert needed
        
        alert = InventoryAlert(
            alert_type=alert_type,
            severity=severity,
            item_type=item_type,
            item_id=item_id,
            item_name=item_name,
            message=message,
            current_stock=current_stock,
            minimum_stock=minimum_stock
        )
        
        session.add(alert)
        
        return {
            'alert_type': alert_type,
            'severity': severity,
            'item_name': item_name,
            'message': message
        }
    
    def get_low_stock_alerts(self, limit: int = 50) -> List[Dict[str, Any]]:
        """Get current low stock alerts"""
        
        if self._use_context_manager:
            with self._get_session() as session:
                return self._get_low_stock_alerts_impl(session, limit)
        else:
            return self._get_low_stock_alerts_impl(self.session, limit)
    
    def _get_low_stock_alerts_impl(self, session: Session, limit: int) -> List[Dict[str, Any]]:
        """Internal implementation of getting alerts"""
        
        alerts = session.query(InventoryAlert).filter(
            InventoryAlert.is_resolved == False
        ).order_by(
            desc(InventoryAlert.severity),
            desc(InventoryAlert.created_at)
        ).limit(limit).all()
        
        return [
            {
                'id': alert.id,
                'alert_type': alert.alert_type,
                'severity': alert.severity,
                'item_type': alert.item_type,
                'item_id': alert.item_id,
                'item_name': alert.item_name,
                'message': alert.message,
                'current_stock': float(alert.current_stock) if alert.current_stock else None,
                'minimum_stock': float(alert.minimum_stock) if alert.minimum_stock else None,
                'created_at': alert.created_at.isoformat()
            }
            for alert in alerts
        ]
