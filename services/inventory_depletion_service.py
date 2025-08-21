# Inventory Depletion Service
from sqlalchemy.orm import Session
from sqlalchemy import text
from typing import List, Dict, Any, Optional
import logging
from decimal import Decimal
from datetime import datetime

logger = logging.getLogger(__name__)

class InventoryDepletionService:
    """
    Service to handle inventory depletion logic for raw materials and prep items.
    
    Key Logic:
    1. When prep items are made -> Raw materials are depleted
    2. When orders are placed -> Prep items are depleted (not raw materials used in prep)
    3. When orders are placed -> Raw materials used directly in menu items are depleted
    
    This prevents double-depletion of raw materials.
    """
    
    def __init__(self, db: Session):
        self.db = db
    
    async def process_prep_item_production(self, prep_item_id: int, quantity_produced: float, 
                                         employee_id: int, location_id: int = 1) -> Dict[str, Any]:
        """
        Process prep item production and deplete raw materials.
        
        Args:
            prep_item_id: ID of the prep item being made
            quantity_produced: Amount of prep item produced
            employee_id: Employee making the prep item
            location_id: Location where production occurs
            
        Returns:
            Dictionary with production log ID and depletion details
        """
        try:
            # Get prep item recipe
            recipe_query = """
            SELECT 
                pr.id as recipe_id,
                pr.quantity_required,
                pr.unit,
                pr.waste_percentage,
                rm.id as material_id,
                rm.material_name,
                rm.current_stock,
                rm.base_unit,
                rm.cost_per_unit,
                p.prep_item_name,
                p.yield_quantity,
                p.yield_unit
            FROM analytics_schema.prep_item_recipes pr
            JOIN analytics_schema.raw_materials rm ON pr.raw_material_id = rm.id
            JOIN analytics_schema.prep_items p ON pr.prep_item_id = p.id
            WHERE pr.prep_item_id = :prep_item_id
            ORDER BY pr.order_in_recipe
            """
            
            recipe_components = self.db.execute(text(recipe_query), {
                "prep_item_id": prep_item_id
            }).fetchall()
            
            if not recipe_components:
                raise ValueError(f"No recipe found for prep item ID {prep_item_id}")
            
            prep_item_info = recipe_components[0]
            
            # Calculate how many batches we're making
            batches = quantity_produced / float(prep_item_info.yield_quantity)
            
            # Track depletion details
            depletion_details = []
            total_cost = Decimal('0.00')
            
            # Process each ingredient
            for component in recipe_components:
                # Calculate actual usage including waste
                base_usage = float(component.quantity_required) * batches
                waste_factor = 1 + (float(component.waste_percentage or 0) / 100)
                actual_usage = base_usage * waste_factor
                
                # Check if enough stock available
                if float(component.current_stock) < actual_usage:
                    logger.warning(f"Insufficient stock for {component.material_name}. "
                                 f"Required: {actual_usage}, Available: {component.current_stock}")
                    # You might want to either fail or use available stock
                    actual_usage = min(actual_usage, float(component.current_stock))
                
                # Update raw material stock
                update_query = """
                UPDATE analytics_schema.raw_materials 
                SET current_stock = current_stock - :usage,
                    updated_at = CURRENT_TIMESTAMP
                WHERE id = :material_id
                """
                
                self.db.execute(text(update_query), {
                    "usage": actual_usage,
                    "material_id": component.material_id
                })
                
                # Calculate cost contribution
                ingredient_cost = Decimal(str(actual_usage)) * Decimal(str(component.cost_per_unit))
                total_cost += ingredient_cost
                
                depletion_details.append({
                    "material_id": component.material_id,
                    "material_name": component.material_name,
                    "usage": actual_usage,
                    "unit": component.unit,
                    "waste_percentage": float(component.waste_percentage or 0),
                    "cost": float(ingredient_cost),
                    "remaining_stock": float(component.current_stock) - actual_usage
                })
                
                logger.info(f"Depleted {actual_usage} {component.unit} of {component.material_name}")
            
            # Create production log entry
            production_log_query = """
            INSERT INTO analytics_schema.prep_production_log 
            (prep_item_id, location_id, employee_id, batch_number, quantity_produced, 
             unit, production_date, start_time, end_time, total_cost, 
             ingredient_cost, labor_cost, overhead_cost, utilization_percentage, 
             expires_at, notes, created_at)
            VALUES 
            (:prep_item_id, :location_id, :employee_id, :batch_number, :quantity_produced,
             :unit, CURRENT_DATE, CURRENT_TIME, CURRENT_TIME, :total_cost,
             :ingredient_cost, 0, 0, 100, 
             CURRENT_TIMESTAMP + (SELECT shelf_life_hours FROM analytics_schema.prep_items WHERE id = :prep_item_id) * INTERVAL '1 hour',
             :notes, CURRENT_TIMESTAMP)
            RETURNING id
            """
            
            batch_number = f"BATCH_{prep_item_id}_{datetime.now().strftime('%Y%m%d_%H%M%S')}"
            notes = f"Produced {quantity_produced} {prep_item_info.yield_unit} of {prep_item_info.prep_item_name}"
            
            production_result = self.db.execute(text(production_log_query), {
                "prep_item_id": prep_item_id,
                "location_id": location_id,
                "employee_id": employee_id,
                "batch_number": batch_number,
                "quantity_produced": quantity_produced,
                "unit": prep_item_info.yield_unit,
                "total_cost": float(total_cost),
                "ingredient_cost": float(total_cost),
                "notes": notes
            }).fetchone()
            
            production_log_id = production_result[0]
            
            # Update prep item stock (if you track prep item inventory)
            prep_stock_query = """
            UPDATE analytics_schema.prep_items 
            SET current_stock = COALESCE(current_stock, 0) + :quantity_produced,
                updated_at = CURRENT_TIMESTAMP
            WHERE id = :prep_item_id
            """
            
            self.db.execute(text(prep_stock_query), {
                "quantity_produced": quantity_produced,
                "prep_item_id": prep_item_id
            })
            
            self.db.commit()
            
            return {
                "production_log_id": production_log_id,
                "batch_number": batch_number,
                "quantity_produced": quantity_produced,
                "total_cost": float(total_cost),
                "depletion_details": depletion_details,
                "prep_item_name": prep_item_info.prep_item_name
            }
            
        except Exception as e:
            self.db.rollback()
            logger.error(f"Error processing prep item production: {str(e)}")
            raise
    
    async def process_order_depletion(self, order_items: List[Dict[str, Any]], 
                                    transaction_id: str = None) -> Dict[str, Any]:
        """
        Process order and deplete inventory according to the logic:
        - Prep items are depleted directly
        - Raw materials used directly in menu items are depleted
        - Raw materials used in prep items are NOT depleted (already depleted during prep)
        
        Args:
            order_items: List of {"menu_item_id": int, "quantity": int}
            transaction_id: Optional transaction ID for tracking
            
        Returns:
            Dictionary with depletion details
        """
        try:
            depletion_summary = {
                "prep_items_depleted": [],
                "raw_materials_depleted": [],
                "total_items_processed": len(order_items),
                "transaction_id": transaction_id
            }
            
            for order_item in order_items:
                menu_item_id = order_item["menu_item_id"]
                quantity_ordered = order_item["quantity"]
                
                # Get menu item recipe components
                recipe_query = """
                SELECT 
                    mr.quantity_required,
                    mr.unit,
                    mr.raw_material_id,
                    mr.prep_item_id,
                    rm.material_name,
                    rm.current_stock as material_stock,
                    rm.base_unit as material_unit,
                    p.prep_item_name,
                    p.current_stock as prep_stock,
                    p.yield_unit as prep_unit,
                    mi.item_name as menu_item_name
                FROM analytics_schema.menu_item_recipes mr
                JOIN analytics_schema.menu_items mi ON mr.menu_item_id = mi.id
                LEFT JOIN analytics_schema.raw_materials rm ON mr.raw_material_id = rm.id
                LEFT JOIN analytics_schema.prep_items p ON mr.prep_item_id = p.id
                WHERE mr.menu_item_id = :menu_item_id
                ORDER BY mr.order_in_recipe
                """
                
                recipe_components = self.db.execute(text(recipe_query), {
                    "menu_item_id": menu_item_id
                }).fetchall()
                
                if not recipe_components:
                    logger.warning(f"No recipe found for menu item ID {menu_item_id}")
                    continue
                
                menu_item_name = recipe_components[0].menu_item_name
                
                # Process each component
                for component in recipe_components:
                    usage = float(component.quantity_required) * quantity_ordered
                    
                    if component.prep_item_id:
                        # This is a prep item - deplete prep item inventory
                        prep_item_name = component.prep_item_name
                        current_prep_stock = float(component.prep_stock or 0)
                        
                        if current_prep_stock < usage:
                            logger.warning(f"Insufficient prep item stock for {prep_item_name}. "
                                         f"Required: {usage}, Available: {current_prep_stock}")
                            usage = min(usage, current_prep_stock)
                        
                        # Update prep item stock
                        update_prep_query = """
                        UPDATE analytics_schema.prep_items 
                        SET current_stock = GREATEST(0, COALESCE(current_stock, 0) - :usage),
                            updated_at = CURRENT_TIMESTAMP
                        WHERE id = :prep_item_id
                        """
                        
                        self.db.execute(text(update_prep_query), {
                            "usage": usage,
                            "prep_item_id": component.prep_item_id
                        })
                        
                        depletion_summary["prep_items_depleted"].append({
                            "prep_item_id": component.prep_item_id,
                            "prep_item_name": prep_item_name,
                            "usage": usage,
                            "unit": component.prep_unit,
                            "menu_item": menu_item_name,
                            "quantity_ordered": quantity_ordered,
                            "remaining_stock": max(0, current_prep_stock - usage)
                        })
                        
                        logger.info(f"Depleted {usage} {component.prep_unit} of prep item {prep_item_name}")
                    
                    elif component.raw_material_id:
                        # This is a raw material used directly - deplete raw material inventory
                        material_name = component.material_name
                        current_material_stock = float(component.material_stock or 0)
                        
                        if current_material_stock < usage:
                            logger.warning(f"Insufficient raw material stock for {material_name}. "
                                         f"Required: {usage}, Available: {current_material_stock}")
                            usage = min(usage, current_material_stock)
                        
                        # Update raw material stock
                        update_material_query = """
                        UPDATE analytics_schema.raw_materials 
                        SET current_stock = GREATEST(0, current_stock - :usage),
                            updated_at = CURRENT_TIMESTAMP
                        WHERE id = :material_id
                        """
                        
                        self.db.execute(text(update_material_query), {
                            "usage": usage,
                            "material_id": component.raw_material_id
                        })
                        
                        depletion_summary["raw_materials_depleted"].append({
                            "material_id": component.raw_material_id,
                            "material_name": material_name,
                            "usage": usage,
                            "unit": component.material_unit,
                            "menu_item": menu_item_name,
                            "quantity_ordered": quantity_ordered,
                            "remaining_stock": max(0, current_material_stock - usage)
                        })
                        
                        logger.info(f"Depleted {usage} {component.material_unit} of raw material {material_name}")
                
                # Create transaction item record for tracking
                if transaction_id:
                    transaction_item_query = """
                    INSERT INTO analytics_schema.transaction_items 
                    (transaction_id, item_id, item_name, item_category, quantity, 
                     unit_price, total_price, inventory_deduction, created_at)
                    VALUES 
                    (:transaction_id, :item_id, :item_name, 'menu_item', :quantity,
                     (SELECT base_price FROM analytics_schema.menu_items WHERE id = :item_id),
                     (SELECT base_price FROM analytics_schema.menu_items WHERE id = :item_id) * :quantity,
                     :inventory_deduction, CURRENT_TIMESTAMP)
                    """
                    
                    # Create inventory deduction JSON
                    inventory_deduction = {}
                    for prep_item in [d for d in depletion_summary["prep_items_depleted"] if d["menu_item"] == menu_item_name]:
                        inventory_deduction[f"prep_{prep_item['prep_item_id']}"] = prep_item["usage"]
                    
                    for raw_item in [d for d in depletion_summary["raw_materials_depleted"] if d["menu_item"] == menu_item_name]:
                        inventory_deduction[f"material_{raw_item['material_id']}"] = raw_item["usage"]
                    
                    self.db.execute(text(transaction_item_query), {
                        "transaction_id": transaction_id,
                        "item_id": menu_item_id,
                        "item_name": menu_item_name,
                        "quantity": quantity_ordered,
                        "inventory_deduction": str(inventory_deduction)  # Convert to JSON string
                    })
            
            self.db.commit()
            
            return depletion_summary
            
        except Exception as e:
            self.db.rollback()
            logger.error(f"Error processing order depletion: {str(e)}")
            raise
    
    async def get_inventory_status(self) -> Dict[str, Any]:
        """Get current inventory status with low stock alerts."""
        try:
            # Get raw materials status
            raw_materials_query = """
            SELECT 
                id,
                material_name,
                current_stock,
                minimum_stock,
                maximum_stock,
                base_unit,
                cost_per_unit,
                CASE 
                    WHEN current_stock <= minimum_stock THEN 'critical'
                    WHEN current_stock <= minimum_stock * 1.5 THEN 'low'
                    WHEN current_stock >= maximum_stock THEN 'overstocked'
                    ELSE 'normal'
                END as status
            FROM analytics_schema.raw_materials
            WHERE is_active = true
            ORDER BY 
                CASE 
                    WHEN current_stock <= minimum_stock THEN 1
                    WHEN current_stock <= minimum_stock * 1.5 THEN 2
                    ELSE 3
                END,
                material_name
            """
            
            raw_materials = self.db.execute(text(raw_materials_query)).fetchall()
            
            # Get prep items status
            prep_items_query = """
            SELECT 
                id,
                prep_item_name,
                COALESCE(current_stock, 0) as current_stock,
                yield_unit,
                shelf_life_hours,
                CASE 
                    WHEN COALESCE(current_stock, 0) = 0 THEN 'out_of_stock'
                    WHEN COALESCE(current_stock, 0) <= 5 THEN 'low'  -- Assume 5 as minimum for prep items
                    ELSE 'normal'
                END as status
            FROM analytics_schema.prep_items
            WHERE is_active = true
            ORDER BY 
                CASE 
                    WHEN COALESCE(current_stock, 0) = 0 THEN 1
                    WHEN COALESCE(current_stock, 0) <= 5 THEN 2
                    ELSE 3
                END,
                prep_item_name
            """
            
            prep_items = self.db.execute(text(prep_items_query)).fetchall()
            
            # Calculate summary statistics
            total_raw_materials = len(raw_materials)
            critical_raw_materials = len([rm for rm in raw_materials if rm.status == 'critical'])
            low_raw_materials = len([rm for rm in raw_materials if rm.status == 'low'])
            
            total_prep_items = len(prep_items)
            out_of_stock_prep = len([pi for pi in prep_items if pi.status == 'out_of_stock'])
            low_prep_items = len([pi for pi in prep_items if pi.status == 'low'])
            
            return {
                "raw_materials": {
                    "total": total_raw_materials,
                    "critical": critical_raw_materials,
                    "low": low_raw_materials,
                    "normal": total_raw_materials - critical_raw_materials - low_raw_materials,
                    "items": [dict(rm._mapping) for rm in raw_materials]
                },
                "prep_items": {
                    "total": total_prep_items,
                    "out_of_stock": out_of_stock_prep,
                    "low": low_prep_items,
                    "normal": total_prep_items - out_of_stock_prep - low_prep_items,
                    "items": [dict(pi._mapping) for pi in prep_items]
                },
                "alerts": {
                    "critical_items": critical_raw_materials + out_of_stock_prep,
                    "total_alerts": critical_raw_materials + low_raw_materials + out_of_stock_prep + low_prep_items
                }
            }
            
        except Exception as e:
            logger.error(f"Error getting inventory status: {str(e)}")
            raise
    
    async def simulate_order_impact(self, order_items: List[Dict[str, Any]]) -> Dict[str, Any]:
        """
        Simulate order impact without actually depleting inventory.
        Useful for checking stock availability before processing orders.
        """
        try:
            impact_summary = {
                "can_fulfill": True,
                "prep_items_impact": [],
                "raw_materials_impact": [],
                "insufficient_items": []
            }
            
            for order_item in order_items:
                menu_item_id = order_item["menu_item_id"]
                quantity_ordered = order_item["quantity"]
                
                # Get menu item recipe components (same query as process_order_depletion)
                recipe_query = """
                SELECT 
                    mr.quantity_required,
                    mr.unit,
                    mr.raw_material_id,
                    mr.prep_item_id,
                    rm.material_name,
                    rm.current_stock as material_stock,
                    rm.base_unit as material_unit,
                    p.prep_item_name,
                    p.current_stock as prep_stock,
                    p.yield_unit as prep_unit,
                    mi.item_name as menu_item_name
                FROM analytics_schema.menu_item_recipes mr
                JOIN analytics_schema.menu_items mi ON mr.menu_item_id = mi.id
                LEFT JOIN analytics_schema.raw_materials rm ON mr.raw_material_id = rm.id
                LEFT JOIN analytics_schema.prep_items p ON mr.prep_item_id = p.id
                WHERE mr.menu_item_id = :menu_item_id
                """
                
                recipe_components = self.db.execute(text(recipe_query), {
                    "menu_item_id": menu_item_id
                }).fetchall()
                
                if not recipe_components:
                    continue
                
                menu_item_name = recipe_components[0].menu_item_name
                
                for component in recipe_components:
                    usage = float(component.quantity_required) * quantity_ordered
                    
                    if component.prep_item_id:
                        current_stock = float(component.prep_stock or 0)
                        sufficient = current_stock >= usage
                        
                        if not sufficient:
                            impact_summary["can_fulfill"] = False
                            impact_summary["insufficient_items"].append({
                                "type": "prep_item",
                                "name": component.prep_item_name,
                                "required": usage,
                                "available": current_stock,
                                "deficit": usage - current_stock
                            })
                        
                        impact_summary["prep_items_impact"].append({
                            "prep_item_name": component.prep_item_name,
                            "usage": usage,
                            "current_stock": current_stock,
                            "remaining_after": max(0, current_stock - usage),
                            "sufficient": sufficient
                        })
                    
                    elif component.raw_material_id:
                        current_stock = float(component.material_stock or 0)
                        sufficient = current_stock >= usage
                        
                        if not sufficient:
                            impact_summary["can_fulfill"] = False
                            impact_summary["insufficient_items"].append({
                                "type": "raw_material",
                                "name": component.material_name,
                                "required": usage,
                                "available": current_stock,
                                "deficit": usage - current_stock
                            })
                        
                        impact_summary["raw_materials_impact"].append({
                            "material_name": component.material_name,
                            "usage": usage,
                            "current_stock": current_stock,
                            "remaining_after": max(0, current_stock - usage),
                            "sufficient": sufficient
                        })
            
            return impact_summary
            
        except Exception as e:
            logger.error(f"Error simulating order impact: {str(e)}")
            raise
