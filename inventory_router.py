# Inventory Management API Routes
from fastapi import APIRouter, Depends, HTTPException
from typing import List, Dict, Any, Optional
from pydantic import BaseModel
import logging
import os

logger = logging.getLogger(__name__)

# Check if database is available
try:
    # Try to import database connection
    from database import get_db
    from services.inventory_service import InventoryService
    from sqlalchemy.orm import Session
    from sqlalchemy import text
    DATABASE_AVAILABLE = True
    logger.info("✅ Database connection available")
except ImportError as e:
    logger.warning(f"❌ Database connection failed: {e}")
    DATABASE_AVAILABLE = False
    
    # Create dummy Session and functions
    class Session:
        pass
    
    def get_db():
        return None
    
    def text(query: str):
        return query
    
    class InventoryService:
        def __init__(self, db):
            pass

router = APIRouter(prefix="/api/inventory", tags=["inventory"])

# Pydantic models for request/response
class PrepItemProductionRequest(BaseModel):
    prep_item_id: int
    quantity_produced: float
    employee_id: int
    location_id: Optional[int] = 1

class OrderItem(BaseModel):
    menu_item_id: int
    quantity: int

class OrderDepletionRequest(BaseModel):
    order_items: List[OrderItem]
    transaction_id: Optional[str] = None

class StockUpdateRequest(BaseModel):
    new_stock: float
    reason: Optional[str] = "manual_update"

class WasteLogRequest(BaseModel):
    item_type: str  # 'raw_material' | 'prep_item'
    item_id: int
    quantity: float
    reason: str
    notes: Optional[str] = None
    waste_date: Optional[str] = None  # ISO date string

@router.get("/raw-materials")
async def get_raw_materials(
    category: Optional[str] = None,
    active_only: bool = True,
    db: Session = Depends(get_db)
):
    """Get all raw materials with optional filtering"""
    try:
        if not DATABASE_AVAILABLE:
            # Gate mocks behind env flag; default to no mock data
            enable_mocks = os.getenv("ENABLE_INVENTORY_MOCKS", "false").lower() == "true"
            if enable_mocks:
                # Return mock data when database is not available AND mocks enabled
                return {
                    "success": True,
                    "data": [
                        {
                            "id": 1,
                            "material_name": "Flour",
                            "material_code": "FLOUR-001",
                            "material_category": "Grains",
                            "supplier_name": "Local Supplier",
                            "base_unit": "kg",
                            "cost_per_unit": 2.50,
                            "currency": "GBP",
                            "current_stock": 15.0,
                            "minimum_stock": 10.0,
                            "reorder_point": 12.0,
                            "shelf_life_days": 30,
                            "is_active": True
                        }
                    ],
                    "count": 1
                }
            # Return empty dataset when mocks disabled
            return {"success": True, "data": [], "count": 0}
        
        service = InventoryService(db)
        materials = await service.get_raw_materials(category, active_only)
        return {
            "success": True,
            "data": materials,
            "count": len(materials)
        }
    except Exception as e:
        logger.error(f"Error fetching raw materials: {str(e)}")
        raise HTTPException(status_code=500, detail=str(e))

@router.get("/prep-items")
async def get_prep_items(
    category: Optional[str] = None,
    active_only: bool = True,
    db: Session = Depends(get_db)
):
    """Get all prep items with optional filtering"""
    try:
        if not DATABASE_AVAILABLE:
            # Gate mocks behind env flag; default to no mock data
            enable_mocks = os.getenv("ENABLE_INVENTORY_MOCKS", "false").lower() == "true"
            if enable_mocks:
                return {
                    "success": True,
                    "data": [
                        {
                            "id": 1,
                            "prep_item_name": "Pizza Dough",
                            "prep_item_code": "DOUGH-001",
                            "category": "Bakery",
                            "yield_quantity": 10.0,
                            "yield_unit": "pieces",
                            "prep_time_minutes": 120,
                            "shelf_life_hours": 24,
                            "cost_per_portion": 1.50,
                            "current_stock": 8.0,
                            "is_active": True
                        }
                    ],
                    "count": 1
                }
            return {"success": True, "data": [], "count": 0}
        
        service = InventoryService(db)
        prep_items = await service.get_prep_items(category, active_only)
        return {
            "success": True,
            "data": prep_items,
            "count": len(prep_items)
        }
    except Exception as e:
        logger.error(f"Error fetching prep items: {str(e)}")
        raise HTTPException(status_code=500, detail=str(e))

@router.get("/prep-items/{prep_item_id}/recipe")
async def get_prep_item_recipe(
    prep_item_id: int,
    db: Session = Depends(get_db)
):
    """Get recipe ingredients for a specific prep item"""
    try:
        service = InventoryService(db)
        recipe = await service.get_prep_item_recipes(prep_item_id)
        return {
            "success": True,
            "data": recipe,
            "prep_item_id": prep_item_id
        }
    except Exception as e:
        logger.error(f"Error fetching prep item recipe: {str(e)}")
        raise HTTPException(status_code=500, detail=str(e))

@router.get("/menu-items/{menu_item_id}/recipe")
async def get_menu_item_recipe(
    menu_item_id: int,
    db: Session = Depends(get_db)
):
    """Get recipe components for a specific menu item"""
    try:
        service = InventoryService(db)
        recipe = await service.get_menu_item_recipes(menu_item_id)
        return {
            "success": True,
            "data": recipe,
            "menu_item_id": menu_item_id
        }
    except Exception as e:
        logger.error(f"Error fetching menu item recipe: {str(e)}")
        raise HTTPException(status_code=500, detail=str(e))

@router.get("/status")
async def get_inventory_status(db: Session = Depends(get_db)):
    """Get comprehensive inventory status with alerts"""
    try:
        service = InventoryService(db)
        status = await service.get_inventory_status()
        return {
            "success": True,
            "data": status
        }
    except Exception as e:
        logger.error(f"Error fetching inventory status: {str(e)}")
        raise HTTPException(status_code=500, detail=str(e))

@router.get("/alerts")
async def get_inventory_alerts(
    unacknowledged_only: bool = False,
    db: Session = Depends(get_db)
):
    """Get all inventory alerts"""
    try:
        if not DATABASE_AVAILABLE:
            # Gate mocks behind env flag; default to no mock alerts
            enable_mocks = os.getenv("ENABLE_INVENTORY_MOCKS", "false").lower() == "true"
            if enable_mocks:
                mock_alerts = [
                    {
                        "id": 1,
                        "alert_type": "low_stock",
                        "severity": "high",
                        "message": "Tomatoes are running low - only 5kg remaining",
                        "current_level": 5.0,
                        "threshold_level": 8.0,
                        "material_name": "Tomatoes",
                        "is_acknowledged": False,
                        "created_at": "2025-08-18T10:00:00Z"
                    },
                    {
                        "id": 2,
                        "alert_type": "reorder_needed", 
                        "severity": "medium",
                        "message": "Flour is below reorder point - consider restocking",
                        "current_level": 15.0,
                        "threshold_level": 12.0,
                        "material_name": "Flour",
                        "is_acknowledged": False,
                        "created_at": "2025-08-18T09:30:00Z"
                    }
                ]
                
                if unacknowledged_only:
                    mock_alerts = [a for a in mock_alerts if not a.get("is_acknowledged", False)]
                
                return {
                    "success": True,
                    "data": mock_alerts,
                    "count": len(mock_alerts),
                    "critical_count": len([a for a in mock_alerts if a.get("severity") in ["critical", "high"]])
                }
            return {"success": True, "data": [], "count": 0, "critical_count": 0}
        
        service = InventoryService(db)
        alerts = await service.generate_low_stock_alerts()
        
        if unacknowledged_only:
            alerts = [a for a in alerts if not a.get("is_acknowledged", False)]
        
        return {
            "success": True,
            "data": alerts,
            "count": len(alerts),
            "critical_count": len([a for a in alerts if a.get("severity") in ["critical", "high"]])
        }
    except Exception as e:
        logger.error(f"Error fetching inventory alerts: {str(e)}")
        raise HTTPException(status_code=500, detail=str(e))

@router.get("/low-stock")
async def get_low_stock_items(db: Session = Depends(get_db)):
    """Get items with low stock levels"""
    try:
        if not DATABASE_AVAILABLE:
            # Gate mocks behind env flag; default to no low stock data
            enable_mocks = os.getenv("ENABLE_INVENTORY_MOCKS", "false").lower() == "true"
            if enable_mocks:
                return {
                    "success": True,
                    "data": {
                        "raw_materials": [],
                        "prep_items": []
                    },
                    "summary": {
                        "total_low_stock": 0,
                        "raw_materials_count": 0,
                        "prep_items_count": 0
                    }
                }
            return {
                "success": True,
                "data": {"raw_materials": [], "prep_items": []},
                "summary": {"total_low_stock": 0, "raw_materials_count": 0, "prep_items_count": 0}
            }
        
        service = InventoryService(db)
        
        # Get low stock raw materials
        raw_materials = await service.get_raw_materials(active_only=True)
        low_stock_materials = [
            material for material in raw_materials 
            if material.get('current_stock', 0) <= material.get('minimum_stock', 0)
        ]
        
        # Get low stock prep items  
        prep_items = await service.get_prep_items(active_only=True)
        low_stock_prep_items = [
            item for item in prep_items
            if item.get('current_stock', 0) <= item.get('minimum_stock', 0)
        ]
        
        return {
            "success": True,
            "data": {
                "raw_materials": low_stock_materials,
                "prep_items": low_stock_prep_items
            },
            "summary": {
                "total_low_stock": len(low_stock_materials) + len(low_stock_prep_items),
                "raw_materials_count": len(low_stock_materials),
                "prep_items_count": len(low_stock_prep_items)
            }
        }
    except Exception as e:
        logger.error(f"Error fetching low stock items: {str(e)}")
        raise HTTPException(status_code=500, detail=str(e))

@router.post("/prep-items/produce")
async def produce_prep_item(
    request: PrepItemProductionRequest,
    db: Session = Depends(get_db)
):
    """
    Process prep item production and deplete raw materials.
    This implements the logic: When prep items are made -> Raw materials are depleted
    """
    try:
        service = InventoryService(db)
        result = await service.process_prep_item_production(
            request.prep_item_id,
            request.quantity_produced,
            request.employee_id,
            request.location_id
        )
        return {
            "success": True,
            "message": f"Successfully produced {result['quantity_produced']} units of {result['prep_item_name']}",
            "data": result
        }
    except ValueError as e:
        raise HTTPException(status_code=400, detail=str(e))
    except Exception as e:
        logger.error(f"Error processing prep item production: {str(e)}")
        raise HTTPException(status_code=500, detail=str(e))

@router.post("/orders/process")
async def process_order(
    request: OrderDepletionRequest,
    db: Session = Depends(get_db)
):
    """
    Process order and deplete inventory according to the depletion logic:
    - Prep items are depleted directly
    - Raw materials used directly in menu items are depleted
    - Raw materials used in prep items are NOT depleted (already depleted during prep)
    """
    try:
        service = InventoryService(db)
        
        # Convert Pydantic models to dictionaries
        order_items = [{"menu_item_id": item.menu_item_id, "quantity": item.quantity} 
                      for item in request.order_items]
        
        result = await service.process_order_depletion(order_items, request.transaction_id)
        
        total_prep_depleted = len(result["prep_items_depleted"])
        total_raw_depleted = len(result["raw_materials_depleted"])
        
        return {
            "success": True,
            "message": f"Order processed successfully. Depleted {total_prep_depleted} prep items and {total_raw_depleted} raw materials.",
            "data": result
        }
    except Exception as e:
        logger.error(f"Error processing order: {str(e)}")
        raise HTTPException(status_code=500, detail=str(e))

@router.post("/orders/simulate")
async def simulate_order(
    request: OrderDepletionRequest,
    db: Session = Depends(get_db)
):
    """
    Simulate order impact without actually depleting inventory.
    Useful for checking stock availability before processing orders.
    """
    try:
        service = InventoryService(db)
        
        # Convert Pydantic models to dictionaries
        order_items = [{"menu_item_id": item.menu_item_id, "quantity": item.quantity} 
                      for item in request.order_items]
        
        result = await service.simulate_order_impact(order_items)
        
        return {
            "success": True,
            "data": result,
            "can_fulfill": result["can_fulfill"],
            "insufficient_items_count": len(result["insufficient_items"])
        }
    except Exception as e:
        logger.error(f"Error simulating order: {str(e)}")
        raise HTTPException(status_code=500, detail=str(e))

@router.put("/raw-materials/{material_id}/stock")
async def update_raw_material_stock(
    material_id: int,
    request: StockUpdateRequest,
    db: Session = Depends(get_db)
):
    """Update raw material stock levels"""
    try:
        service = InventoryService(db)
        result = await service.update_raw_material_stock(
            material_id,
            request.new_stock,
            request.reason
        )
        return {
            "success": True,
            "message": f"Updated {result['material_name']} stock to {result['new_stock']}",
            "data": result
        }
    except ValueError as e:
        raise HTTPException(status_code=404, detail=str(e))
    except Exception as e:
        logger.error(f"Error updating raw material stock: {str(e)}")
        raise HTTPException(status_code=500, detail=str(e))

@router.put("/prep-items/{prep_item_id}/stock")
async def update_prep_item_stock(
    prep_item_id: int,
    request: StockUpdateRequest,
    db: Session = Depends(get_db)
):
    """Update prep item stock levels"""
    try:
        service = InventoryService(db)
        result = await service.update_prep_item_stock(
            prep_item_id,
            request.new_stock,
            request.reason
        )
        return {
            "success": True,
            "message": f"Updated {result['prep_item_name']} stock to {result['new_stock']}",
            "data": result
        }
    except ValueError as e:
        raise HTTPException(status_code=404, detail=str(e))
    except Exception as e:
        logger.error(f"Error updating prep item stock: {str(e)}")
        raise HTTPException(status_code=500, detail=str(e))

# Additional utility endpoints
@router.get("/categories/raw-materials")
async def get_raw_material_categories(db: Session = Depends(get_db)):
    """Get all unique raw material categories"""
    try:
        query = """
        SELECT DISTINCT material_category 
        FROM analytics_schema.raw_materials 
        WHERE is_active = true 
        ORDER BY material_category
        """
        result = db.execute(text(query)).fetchall()
        categories = [row[0] for row in result]
        
        return {
            "success": True,
            "data": categories
        }
    except Exception as e:
        logger.error(f"Error fetching raw material categories: {str(e)}")
        raise HTTPException(status_code=500, detail=str(e))

@router.get("/categories/prep-items")
async def get_prep_item_categories(db: Session = Depends(get_db)):
    """Get all unique prep item categories"""
    try:
        query = """
        SELECT DISTINCT category 
        FROM analytics_schema.prep_items 
        WHERE is_active = true 
        ORDER BY category
        """
        result = db.execute(text(query)).fetchall()
        categories = [row[0] for row in result]
        
        return {
            "success": True,
            "data": categories
        }
    except Exception as e:
        logger.error(f"Error fetching prep item categories: {str(e)}")
        raise HTTPException(status_code=500, detail=str(e))

# Waste logging endpoints
@router.post("/waste")
async def log_waste(
    request: WasteLogRequest,
    db: Session = Depends(get_db)
):
    """Log inventory waste and decrement stock"""
    try:
        service = InventoryService(db)
        result = await service.log_waste(
            request.item_type,
            request.item_id,
            request.quantity,
            request.reason,
            request.notes,
            request.waste_date,
        )
        return {"success": True, "data": result}
    except ValueError as e:
        raise HTTPException(status_code=400, detail=str(e))
    except Exception as e:
        logger.error(f"Error logging waste: {str(e)}")
        raise HTTPException(status_code=500, detail=str(e))

@router.get("/waste")
async def list_waste_logs(
    item_type: Optional[str] = None,
    limit: int = 100,
    offset: int = 0,
    start_date: Optional[str] = None,
    end_date: Optional[str] = None,
    db: Session = Depends(get_db)
):
    """List waste logs with optional filters"""
    try:
        service = InventoryService(db)
        logs = await service.get_waste_logs(item_type, limit, offset, start_date, end_date)
        return {"success": True, "data": logs, "count": len(logs)}
    except Exception as e:
        logger.error(f"Error listing waste logs: {str(e)}")
        raise HTTPException(status_code=500, detail=str(e))

@router.get("/waste/summary")
async def waste_summary(
    start_date: Optional[str] = None,
    end_date: Optional[str] = None,
    db: Session = Depends(get_db)
):
    """Get waste summary aggregations"""
    try:
        service = InventoryService(db)
        summary = await service.get_waste_summary(start_date, end_date)
        return {"success": True, "data": summary}
    except Exception as e:
        logger.error(f"Error getting waste summary: {str(e)}")
        raise HTTPException(status_code=500, detail=str(e))
