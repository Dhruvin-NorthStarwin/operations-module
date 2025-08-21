# Inventory Management Service
from sqlalchemy.orm import Session
from sqlalchemy import text
from typing import List, Dict, Any, Optional
import logging
from .inventory_depletion_service import InventoryDepletionService

logger = logging.getLogger(__name__)

class InventoryService:
    def __init__(self, db: Session):
        self.db = db
        self.depletion_service = InventoryDepletionService(db)
        # ensure waste log table exists lazily
        try:
            self._ensure_waste_log_table()
        except Exception:
            # don't fail constructor; table will be ensured on first use
            pass
    
    async def get_raw_materials(self, category: Optional[str] = None, 
                              active_only: bool = True) -> List[Dict[str, Any]]:
        """Get all raw materials with optional filtering"""
        try:
            query = """
            SELECT 
                id,
                material_name,
                material_code,
                description,
                material_category,
                supplier_name,
                base_unit,
                conversion_units,
                cost_per_unit,
                currency,
                current_stock,
                minimum_stock,
                maximum_stock,
                reorder_point,
                shelf_life_days,
                storage_requirements,
                allergen_info,
                calories_per_unit,
                protein_per_unit,
                carbs_per_unit,
                fat_per_unit,
                is_active,
                created_at,
                updated_at
            FROM raw_materials
            WHERE (:active_only = false OR is_active = true)
            AND (:category IS NULL OR material_category = :category)
            ORDER BY material_name
            """
            
            result = self.db.execute(text(query), {
                "active_only": active_only,
                "category": category
            }).fetchall()
            
            return [dict(row._mapping) for row in result]
            
        except Exception as e:
            logger.error(f"Error getting raw materials: {str(e)}")
            raise
    
    async def get_prep_items(self, category: Optional[str] = None,
                           active_only: bool = True) -> List[Dict[str, Any]]:
        """Get all prep items with optional filtering"""
        try:
            query = """
            SELECT 
                id,
                prep_item_name,
                prep_item_code,
                description,
                category,
                subcategory,
                prep_type,
                storage_type,
                yield_quantity,
                yield_unit,
                portion_size,
                portion_unit,
                portions_per_batch,
                prep_time_minutes,
                cook_time_minutes,
                total_time_minutes,
                shelf_life_hours,
                storage_instructions,
                preparation_instructions,
                nutritional_info,
                allergen_warnings,
                temperature_requirements,
                quality_standards,
                cost_per_unit,
                COALESCE(current_stock, 0) as current_stock,
                is_active,
                requires_freshness_check,
                created_at,
                updated_at
            FROM prep_items
            WHERE (:active_only = false OR is_active = true)
            AND (:category IS NULL OR category = :category)
            ORDER BY prep_item_name
            """
            
            result = self.db.execute(text(query), {
                "active_only": active_only,
                "category": category
            }).fetchall()
            
            return [dict(row._mapping) for row in result]
            
        except Exception as e:
            logger.error(f"Error getting prep items: {str(e)}")
            raise
    
    async def get_prep_item_recipes(self, prep_item_id: int) -> List[Dict[str, Any]]:
        """Get ingredients for a specific prep item"""
        try:
            query = """
            SELECT 
                pr.id,
                pr.quantity_required,
                pr.unit,
                pr.preparation_notes,
                pr.order_in_recipe,
                pr.is_primary_ingredient,
                pr.cost_contribution,
                pr.waste_percentage,
                rm.id as material_id,
                rm.material_name,
                rm.material_code,
                rm.base_unit,
                rm.cost_per_unit,
                rm.current_stock
            FROM prep_item_recipes pr
            JOIN raw_materials rm ON pr.raw_material_id = rm.id
            WHERE pr.prep_item_id = :prep_item_id
            ORDER BY pr.order_in_recipe, pr.is_primary_ingredient DESC
            """
            
            result = self.db.execute(text(query), {
                "prep_item_id": prep_item_id
            }).fetchall()
            
            return [dict(row._mapping) for row in result]
            
        except Exception as e:
            logger.error(f"Error getting prep item recipes: {str(e)}")
            raise
    
    async def get_menu_item_recipes(self, menu_item_id: int) -> List[Dict[str, Any]]:
        """Get recipe components for a specific menu item"""
        try:
            query = """
            SELECT 
                mr.id,
                mr.quantity_required,
                mr.unit,
                mr.preparation_notes,
                mr.order_in_recipe,
                mr.is_primary_component,
                mr.cost_contribution,
                mr.raw_material_id,
                mr.prep_item_id,
                rm.material_name,
                rm.material_code,
                rm.base_unit as material_unit,
                rm.cost_per_unit as material_cost,
                rm.current_stock as material_stock,
                p.prep_item_name,
                p.prep_item_code,
                p.yield_unit as prep_unit,
                p.cost_per_unit as prep_cost,
                COALESCE(p.current_stock, 0) as prep_stock
            FROM menu_item_recipes mr
            LEFT JOIN raw_materials rm ON mr.raw_material_id = rm.id
            LEFT JOIN prep_items p ON mr.prep_item_id = p.id
            WHERE mr.menu_item_id = :menu_item_id
            ORDER BY mr.order_in_recipe, mr.is_primary_component DESC
            """
            
            result = self.db.execute(text(query), {
                "menu_item_id": menu_item_id
            }).fetchall()
            
            return [dict(row._mapping) for row in result]
            
        except Exception as e:
            logger.error(f"Error getting menu item recipes: {str(e)}")
            raise
    
    async def update_raw_material_stock(self, material_id: int, new_stock: float, 
                                      reason: str = "manual_update") -> Dict[str, Any]:
        """Update raw material stock levels"""
        try:
            # Get current stock for logging
            current_query = """
            SELECT material_name, current_stock 
            FROM raw_materials 
            WHERE id = :material_id
            """
            current_result = self.db.execute(text(current_query), {
                "material_id": material_id
            }).fetchone()
            
            if not current_result:
                raise ValueError(f"Raw material with ID {material_id} not found")
            
            old_stock = float(current_result.current_stock)
            
            # Update stock
            update_query = """
            UPDATE raw_materials 
            SET current_stock = :new_stock,
                updated_at = CURRENT_TIMESTAMP
            WHERE id = :material_id
            RETURNING material_name, current_stock
            """
            
            result = self.db.execute(text(update_query), {
                "material_id": material_id,
                "new_stock": new_stock
            }).fetchone()
            
            self.db.commit()
            
            logger.info(f"Updated {result.material_name} stock from {old_stock} to {new_stock}. Reason: {reason}")
            
            return {
                "material_id": material_id,
                "material_name": result.material_name,
                "old_stock": old_stock,
                "new_stock": float(result.current_stock),
                "change": float(result.current_stock) - old_stock,
                "reason": reason
            }
            
        except Exception as e:
            self.db.rollback()
            logger.error(f"Error updating raw material stock: {str(e)}")
            raise
    
    async def update_prep_item_stock(self, prep_item_id: int, new_stock: float,
                                   reason: str = "manual_update") -> Dict[str, Any]:
        """Update prep item stock levels"""
        try:
            # Get current stock for logging
            current_query = """
            SELECT prep_item_name, COALESCE(current_stock, 0) as current_stock 
            FROM prep_items 
            WHERE id = :prep_item_id
            """
            current_result = self.db.execute(text(current_query), {
                "prep_item_id": prep_item_id
            }).fetchone()
            
            if not current_result:
                raise ValueError(f"Prep item with ID {prep_item_id} not found")
            
            old_stock = float(current_result.current_stock)
            
            # Update stock
            update_query = """
            UPDATE prep_items 
            SET current_stock = :new_stock,
                updated_at = CURRENT_TIMESTAMP
            WHERE id = :prep_item_id
            RETURNING prep_item_name, current_stock
            """
            
            result = self.db.execute(text(update_query), {
                "prep_item_id": prep_item_id,
                "new_stock": new_stock
            }).fetchone()
            
            self.db.commit()
            
            logger.info(f"Updated {result.prep_item_name} stock from {old_stock} to {new_stock}. Reason: {reason}")
            
            return {
                "prep_item_id": prep_item_id,
                "prep_item_name": result.prep_item_name,
                "old_stock": old_stock,
                "new_stock": float(result.current_stock),
                "change": float(result.current_stock) - old_stock,
                "reason": reason
            }
            
        except Exception as e:
            self.db.rollback()
            logger.error(f"Error updating prep item stock: {str(e)}")
            raise
    
    async def process_prep_item_production(self, prep_item_id: int, quantity_produced: float,
                                         employee_id: int, location_id: int = 1) -> Dict[str, Any]:
        """Delegate to depletion service for prep item production"""
        return await self.depletion_service.process_prep_item_production(
            prep_item_id, quantity_produced, employee_id, location_id
        )
    
    async def process_order_depletion(self, order_items: List[Dict[str, Any]], 
                                    transaction_id: str = None) -> Dict[str, Any]:
        """Delegate to depletion service for order processing"""
        return await self.depletion_service.process_order_depletion(order_items, transaction_id)
    
    async def simulate_order_impact(self, order_items: List[Dict[str, Any]]) -> Dict[str, Any]:
        """Delegate to depletion service for order simulation"""
        return await self.depletion_service.simulate_order_impact(order_items)
    
    async def get_inventory_status(self) -> Dict[str, Any]:
        """Delegate to depletion service for inventory status"""
        return await self.depletion_service.get_inventory_status()
    
    async def generate_low_stock_alerts(self) -> List[Dict[str, Any]]:
        """Generate alerts for items that need reordering"""
        try:
            alerts = []
            
            # Raw materials alerts
            raw_materials_query = """
            SELECT 
                id,
                material_name,
                current_stock,
                minimum_stock,
                reorder_point,
                base_unit,
                CASE 
                    WHEN current_stock <= 0 THEN 'out_of_stock'
                    WHEN current_stock <= minimum_stock THEN 'critical'
                    WHEN current_stock <= reorder_point THEN 'low'
                    ELSE 'normal'
                END as alert_level
            FROM raw_materials
            WHERE is_active = true 
            AND current_stock <= reorder_point
            ORDER BY current_stock / GREATEST(minimum_stock, 1) ASC
            """
            
            raw_alerts = self.db.execute(text(raw_materials_query)).fetchall()
            
            for alert in raw_alerts:
                alerts.append({
                    "type": "raw_material",
                    "id": alert.id,
                    "name": alert.material_name,
                    "current_stock": float(alert.current_stock),
                    "minimum_stock": float(alert.minimum_stock),
                    "reorder_point": float(alert.reorder_point),
                    "unit": alert.base_unit,
                    "alert_level": alert.alert_level,
                    "message": self._generate_alert_message("raw_material", alert)
                })
            
            # Prep items alerts
            prep_items_query = """
            SELECT 
                id,
                prep_item_name,
                COALESCE(current_stock, 0) as current_stock,
                yield_unit,
                shelf_life_hours,
                CASE 
                    WHEN COALESCE(current_stock, 0) <= 0 THEN 'out_of_stock'
                    WHEN COALESCE(current_stock, 0) <= 2 THEN 'critical'
                    WHEN COALESCE(current_stock, 0) <= 5 THEN 'low'
                    ELSE 'normal'
                END as alert_level
            FROM prep_items
            WHERE is_active = true 
            AND COALESCE(current_stock, 0) <= 5
            ORDER BY COALESCE(current_stock, 0) ASC
            """
            
            prep_alerts = self.db.execute(text(prep_items_query)).fetchall()
            
            for alert in prep_alerts:
                alerts.append({
                    "type": "prep_item",
                    "id": alert.id,
                    "name": alert.prep_item_name,
                    "current_stock": float(alert.current_stock),
                    "unit": alert.yield_unit,
                    "shelf_life_hours": alert.shelf_life_hours,
                    "alert_level": alert.alert_level,
                    "message": self._generate_alert_message("prep_item", alert)
                })
            
            return alerts
            
        except Exception as e:
            logger.error(f"Error generating low stock alerts: {str(e)}")
            raise
    
    def _generate_alert_message(self, item_type: str, alert) -> str:
        """Generate human-readable alert messages"""
        if item_type == "raw_material":
            if alert.alert_level == "out_of_stock":
                return f"{alert.material_name} is out of stock! Immediate reorder required."
            elif alert.alert_level == "critical":
                return f"{alert.material_name} is critically low ({alert.current_stock} {alert.base_unit}). Reorder now."
            elif alert.alert_level == "low":
                return f"{alert.material_name} is below reorder point ({alert.current_stock}/{alert.reorder_point} {alert.base_unit})."
        
        elif item_type == "prep_item":
            if alert.alert_level == "out_of_stock":
                return f"{alert.prep_item_name} is out of stock! Production needed."
            elif alert.alert_level == "critical":
                return f"{alert.prep_item_name} is critically low ({alert.current_stock} {alert.yield_unit}). Prepare immediately."
            elif alert.alert_level == "low":
                return f"{alert.prep_item_name} is running low ({alert.current_stock} {alert.yield_unit}). Consider preparing more."
        
        return f"{alert.name if hasattr(alert, 'name') else 'Item'} needs attention."

    # --- Waste logging ---
    def _ensure_waste_log_table(self):
        """Create waste_log table if it doesn't exist"""
        create_sql = """
        CREATE TABLE IF NOT EXISTS waste_log (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            item_type TEXT NOT NULL CHECK (item_type IN ('raw_material','prep_item')),
            item_id INTEGER NOT NULL,
            item_name TEXT NOT NULL,
            quantity REAL NOT NULL,
            unit TEXT NOT NULL,
            reason TEXT NOT NULL,
            notes TEXT,
            cost_per_unit REAL DEFAULT 0,
            total_cost REAL DEFAULT 0,
            waste_date TEXT DEFAULT CURRENT_TIMESTAMP,
            created_at TEXT DEFAULT CURRENT_TIMESTAMP
        );
        """
        self.db.execute(text(create_sql))
        self.db.commit()

    async def log_waste(self, item_type: str, item_id: int, quantity: float,
                        reason: str, notes: Optional[str] = None,
                        waste_date: Optional[str] = None) -> Dict[str, Any]:
        """Log waste for a raw material or prep item and update stock"""
        try:
            self._ensure_waste_log_table()

            if item_type not in ("raw_material", "prep_item"):
                raise ValueError("item_type must be 'raw_material' or 'prep_item'")

            if item_type == "raw_material":
                item_query = """
                    SELECT id, material_name AS name, base_unit AS unit, cost_per_unit AS cost, current_stock
                    FROM raw_materials
                    WHERE id = :item_id
                """
            else:
                item_query = """
                    SELECT id, prep_item_name AS name, yield_unit AS unit, cost_per_unit AS cost, COALESCE(current_stock, 0) AS current_stock
                    FROM prep_items
                    WHERE id = :item_id
                """

            row = self.db.execute(text(item_query), {"item_id": item_id}).fetchone()
            if not row:
                raise ValueError(f"Item not found for type {item_type} with id {item_id}")

            name = row.name
            unit = row.unit or "units"
            cost_per_unit = float(row.cost or 0)
            current_stock = float(row.current_stock or 0)

            # compute total cost
            total_cost = round(cost_per_unit * float(quantity), 2)

            # reduce stock but not below zero
            new_stock = max(0.0, current_stock - float(quantity))
            if item_type == "raw_material":
                upd_sql = text("""
                    UPDATE raw_materials SET current_stock = :new_stock, updated_at = CURRENT_TIMESTAMP
                    WHERE id = :item_id
                """)
            else:
                upd_sql = text("""
                    UPDATE prep_items SET current_stock = :new_stock, updated_at = CURRENT_TIMESTAMP
                    WHERE id = :item_id
                """)
            self.db.execute(upd_sql, {"new_stock": new_stock, "item_id": item_id})

            # insert waste record
            insert_sql = text("""
                INSERT INTO waste_log (item_type, item_id, item_name, quantity, unit, reason, notes, cost_per_unit, total_cost, waste_date)
                VALUES (:item_type, :item_id, :item_name, :quantity, :unit, :reason, :notes, :cost_per_unit, :total_cost, COALESCE(:waste_date, CURRENT_TIMESTAMP))
            """)
            self.db.execute(insert_sql, {
                "item_type": item_type,
                "item_id": item_id,
                "item_name": name,
                "quantity": float(quantity),
                "unit": unit,
                "reason": reason,
                "notes": notes,
                "cost_per_unit": cost_per_unit,
                "total_cost": total_cost,
                "waste_date": waste_date,
            })

            self.db.commit()

            return {
                "id": int(self.db.execute(text("SELECT last_insert_rowid()" )).fetchone()[0]),
                "item_type": item_type,
                "item_id": item_id,
                "item_name": name,
                "quantity": float(quantity),
                "unit": unit,
                "reason": reason,
                "notes": notes,
                "cost_per_unit": cost_per_unit,
                "total_cost": total_cost,
                "waste_date": waste_date or None,
                "new_stock": new_stock,
            }
        except Exception as e:
            self.db.rollback()
            logger.error(f"Error logging waste: {str(e)}")
            raise

    async def get_waste_logs(self, item_type: Optional[str] = None, limit: int = 100,
                              offset: int = 0, start_date: Optional[str] = None,
                              end_date: Optional[str] = None) -> List[Dict[str, Any]]:
        """Retrieve waste logs with optional filtering"""
        try:
            self._ensure_waste_log_table()
            where_clauses = ["1=1"]
            params: Dict[str, Any] = {"limit": limit, "offset": offset}
            if item_type in ("raw_material", "prep_item"):
                where_clauses.append("item_type = :item_type")
                params["item_type"] = item_type
            if start_date:
                where_clauses.append("DATE(waste_date) >= DATE(:start_date)")
                params["start_date"] = start_date
            if end_date:
                where_clauses.append("DATE(waste_date) <= DATE(:end_date)")
                params["end_date"] = end_date

            sql = f"""
                SELECT id, item_type, item_id, item_name, quantity, unit, reason, notes, cost_per_unit, total_cost, waste_date, created_at
                FROM waste_log
                WHERE {' AND '.join(where_clauses)}
                ORDER BY datetime(waste_date) DESC, id DESC
                LIMIT :limit OFFSET :offset
            """
            rows = self.db.execute(text(sql), params).fetchall()
            return [dict(r._mapping) for r in rows]
        except Exception as e:
            logger.error(f"Error fetching waste logs: {str(e)}")
            raise

    async def get_waste_summary(self, start_date: Optional[str] = None,
                                end_date: Optional[str] = None) -> Dict[str, Any]:
        """Aggregate waste by day and totals"""
        try:
            self._ensure_waste_log_table()
            where = ["1=1"]
            params: Dict[str, Any] = {}
            if start_date:
                where.append("DATE(waste_date) >= DATE(:start_date)")
                params["start_date"] = start_date
            if end_date:
                where.append("DATE(waste_date) <= DATE(:end_date)")
                params["end_date"] = end_date

            summary_sql = f"""
                SELECT DATE(waste_date) AS date,
                       SUM(total_cost) AS total_cost,
                       SUM(quantity) AS total_quantity,
                       COUNT(*) AS entries
                FROM waste_log
                WHERE {' AND '.join(where)}
                GROUP BY DATE(waste_date)
                ORDER BY DATE(waste_date) DESC
                LIMIT 30
            """
            totals_sql = f"""
                SELECT SUM(total_cost) AS total_cost,
                       SUM(quantity) AS total_quantity,
                       COUNT(*) AS entries
                FROM waste_log
                WHERE {' AND '.join(where)}
            """

            daily = [dict(r._mapping) for r in self.db.execute(text(summary_sql), params).fetchall()]
            totals = dict(self.db.execute(text(totals_sql), params).fetchone() or {})

            return {"daily": daily, "totals": totals}
        except Exception as e:
            logger.error(f"Error fetching waste summary: {str(e)}")
            raise
