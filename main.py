# Operations Service - Inventory + Tables + EPOS + Menu
import os
import logging
from fastapi import FastAPI, HTTPException, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.staticfiles import StaticFiles
from fastapi.templating import Jinja2Templates
from fastapi.responses import HTMLResponse
from dotenv import load_dotenv

# Load environment variables
load_dotenv()

# Configure logging
log_level = os.getenv("LOG_LEVEL", "INFO")
logging.basicConfig(level=getattr(logging, log_level))
logger = logging.getLogger(__name__)

# Environment configuration
ENVIRONMENT = os.getenv("ENVIRONMENT", "production")
DEBUG = os.getenv("DEBUG", "false").lower() == "true"
CORS_ORIGINS = os.getenv("CORS_ORIGINS", "*").split(",")

logger.info(f"🚀 Starting Operations Service in {ENVIRONMENT} mode")
logger.info(f"🔧 Debug mode: {DEBUG}")
logger.info(f"🌐 CORS origins: {CORS_ORIGINS}")

# Try to import routers with fallback
try:
    from inventory_router import router as inventory_router
    INVENTORY_AVAILABLE = True
    logger.info("✅ Inventory router loaded")
except ImportError as e:
    logger.warning(f"❌ Inventory router failed to load: {e}")
    INVENTORY_AVAILABLE = False

try:
    from table_router import router as table_router
    TABLES_AVAILABLE = True
    logger.info("✅ Table router loaded")
except ImportError as e:
    logger.warning(f"❌ Table router failed to load: {e}")
    TABLES_AVAILABLE = False

try:
    from menu_router import router as menu_router
    MENU_AVAILABLE = True
    logger.info("✅ Menu router loaded")
except ImportError as e:
    logger.warning(f"❌ Menu router failed to load: {e}")
    MENU_AVAILABLE = False

try:
    from staff_router import router as staff_router
    STAFF_AVAILABLE = True
    logger.info("✅ Staff router loaded")
except ImportError as e:
    logger.warning(f"❌ Staff router failed to load: {e}")
    STAFF_AVAILABLE = False

app = FastAPI(
    title="RestroManage Operations Service", 
    description="Restaurant Operations Management - Inventory, Tables, EPOS, Menu",
    version="1.0.0"
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=CORS_ORIGINS if CORS_ORIGINS != ["*"] else ["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

# Set up static files and templates
try:
    app.mount("/static", StaticFiles(directory="static"), name="static")
    templates = Jinja2Templates(directory="templates")
    STATIC_FILES_AVAILABLE = True
    logger.info("✅ Static files and templates configured")
except Exception as e:
    logger.warning(f"❌ Static files configuration failed: {e}")
    STATIC_FILES_AVAILABLE = False

# Include routers if available
if INVENTORY_AVAILABLE:
    app.include_router(inventory_router)
    logger.info("✅ Inventory endpoints enabled")

if TABLES_AVAILABLE:
    app.include_router(table_router)
    logger.info("✅ Table endpoints enabled")

if MENU_AVAILABLE:
    app.include_router(menu_router)
    logger.info("✅ Menu endpoints enabled")

if STAFF_AVAILABLE:
    app.include_router(staff_router)
    logger.info("✅ Staff endpoints enabled")

@app.get("/")
async def root():
    return {
        "service": "RestroManage Operations Service",
        "version": "1.0.0",
        "status": "running",
        "environment": ENVIRONMENT,
        "debug": DEBUG,
        "port": int(os.getenv("PORT", "8005")),
        "features": {
            "inventory_management": INVENTORY_AVAILABLE,
            "table_management": TABLES_AVAILABLE,
            "epos_system": os.getenv("ENABLE_EPOS", "false").lower() == "true",
            "menu_management": MENU_AVAILABLE,
            "staff_management": STAFF_AVAILABLE,
            "restaurant_management": os.getenv("ENABLE_RESTAURANT_MANAGEMENT", "true").lower() == "true"
        },
        "endpoints": {
            "health": "/health",
            "docs": "/docs",
            "inventory": "/api/inventory" if INVENTORY_AVAILABLE else "disabled",
            "inventory_dashboard": "/inventory" if STATIC_FILES_AVAILABLE else "disabled",
            "tables": "/api/tables" if TABLES_AVAILABLE else "disabled",
            "menu": "/api/menu" if MENU_AVAILABLE else "disabled",
            "restaurants": "/api/restaurants",
            "restaurant_users": "/api/restaurants/users", 
            "restaurant_by_code": "/api/restaurants/code/{code}"
        },
        "configuration": {
            "cors_origins": CORS_ORIGINS,
            "database_configured": bool(os.getenv("DATABASE_URL")),
            "jwt_configured": bool(os.getenv("JWT_SECRET_KEY"))
        }
    }

@app.get("/health")
async def health_check():
    return {
        "status": "healthy", 
        "service": "operations_service",
        "version": "1.0.0",
        "features_available": {
            "inventory": INVENTORY_AVAILABLE,
            "tables": False,
            "epos": False,
            "menu": False,
            "staff": STAFF_AVAILABLE
        }
    }

@app.get("/api/test-db")
async def test_database():
    """Test database connectivity and return staff data"""
    try:
        import sys
        import os
        
        # Add the correct path for shared imports
        backend_path = os.path.join(os.path.dirname(__file__), '..', '..')
        sys.path.insert(0, backend_path)
        
        from Backend.shared.database.connection import get_session
        from Backend.shared.models.base_models import Staff, Restaurant
        
        db = get_session()
        
        # Test basic query
        staff_count = db.query(Staff).count()
        restaurant_count = db.query(Restaurant).count()
        
        # Get staff for restaurant 10
        restaurant_10_staff = db.query(Staff).filter(
            Staff.restaurant_id == 10, 
            Staff.is_active == True
        ).all()
        
        staff_list = []
        for s in restaurant_10_staff:
            staff_list.append({
                "id": s.id,
                "name": s.name,
                "email": s.email,
                "role": s.role
            })
        
        db.close()
        
        return {
            "status": "success",
            "database_connected": True,
            "total_staff": staff_count,
            "total_restaurants": restaurant_count,
            "restaurant_10_staff": staff_list
        }
        
    except Exception as e:
        return {
            "status": "error",
            "database_connected": False,
            "error": str(e),
            "error_type": type(e).__name__
        }

# ============================================
# INVENTORY MANAGEMENT WEB INTERFACE
# ============================================

@app.get("/inventory", response_class=HTMLResponse)
async def inventory_dashboard(request: Request):
    """Serve the inventory management dashboard"""
    if not STATIC_FILES_AVAILABLE:
        raise HTTPException(status_code=503, detail="Inventory dashboard not available - static files not configured")
    
    try:
        return templates.TemplateResponse("inventory.html", {"request": request})
    except Exception as e:
        logger.error(f"Failed to render inventory template: {e}")
        raise HTTPException(status_code=500, detail="Failed to load inventory dashboard")

# ============================================
# RESTAURANT MANAGEMENT ENDPOINTS 
# ============================================

@app.get("/api/restaurants")
async def get_restaurants():
    """Get all restaurants"""
    return [
        {
            "id": "restaurant1",
            "name": "The Gourmet Kitchen",
            "code": "GK001",
            "logo": "/logos/gourmet-kitchen.png",
            "address": "123 Main Street, Anytown, UK",
            "phone": "(555) 123-4567",
            "email": "info@gourmetkitchen.com",
            "vatRate": 20.0,
            "currency": "GBP",
            "isActive": True,
            "ownerName": "John Smith",
            "businessLicenseNumber": "BL-001",
            "restaurantType": "restaurant",
            "status": "active",
            "created_at": "2025-06-10T00:44:26.256238",
            "updated_at": "2025-06-10T00:44:26.256238"
        },
        {
            "id": "restaurant2",
            "name": "Pasta Paradise",
            "code": "PP002",
            "logo": "/logos/pasta-paradise.png",
            "address": "456 Elm Avenue, Somewhere, UK",
            "phone": "(555) 987-6543",
            "email": "info@pastaparadise.com",
            "vatRate": 20.0,
            "currency": "GBP",
            "isActive": True,
            "ownerName": "Maria Rossi",
            "businessLicenseNumber": "BL-002",
            "restaurantType": "restaurant",
            "status": "active",
            "created_at": "2025-06-10T00:44:26.256238",
            "updated_at": "2025-06-10T00:44:26.256238"
        }
    ]

@app.get("/api/restaurants/users")
async def get_all_restaurant_users():
    """Get all restaurant users"""
    return [
        {
            "id": "user1",
            "username": "admin1",
            "fullName": "Admin User",
            "email": "admin@restaurant.com",
            "phone": "(555) 123-4567",
            "restaurant_id": "restaurant1",
            "restaurant_name": "The Gourmet Kitchen",
            "role": "admin",
            "position": "Manager",
            "pin": "1234",
            "status": "active",
            "hireDate": "2023-01-15",
            "performance": 95,
            "accessLevel": "full",
            "is_active": True,
            "created_at": "2025-06-10T00:44:26.256238"
        },
        {
            "id": "user2",
            "username": "waiter1",
            "fullName": "John Doe",
            "email": "john.d@restaurant.com",
            "phone": "(555) 987-6543",
            "restaurant_id": "restaurant1",
            "restaurant_name": "The Gourmet Kitchen",
            "role": "waiter",
            "position": "Senior Server",
            "pin": "4567",
            "status": "active",
            "hireDate": "2023-03-10",
            "performance": 92,
            "accessLevel": "limited",
            "is_active": True,
            "created_at": "2025-06-10T00:44:26.256238"
        },
        {
            "id": "user3",
            "username": "chef1",
            "fullName": "Chef Maria",
            "email": "maria.c@restaurant.com",
            "phone": "(555) 456-7890",
            "restaurant_id": "restaurant1",
            "restaurant_name": "The Gourmet Kitchen",
            "role": "chef",
            "position": "Head Chef",
            "pin": "7890",
            "status": "active",
            "hireDate": "2022-11-05",
            "performance": 98,
            "accessLevel": "kitchen",
            "is_active": True,
            "created_at": "2025-06-10T00:44:26.256238"
        },
        {
            "id": "user4",
            "username": "admin2",
            "fullName": "Sarah Manager",
            "email": "sarah.m@pastaparadise.com",
            "phone": "(555) 111-2222",
            "restaurant_id": "restaurant2",
            "restaurant_name": "Pasta Paradise",
            "role": "admin",
            "position": "General Manager",
            "pin": "1111",
            "status": "active",
            "hireDate": "2023-02-01",
            "performance": 94,
            "accessLevel": "full",
            "is_active": True,
            "created_at": "2025-06-10T00:44:26.256238"
        },
        {
            "id": "user5",
            "username": "waiter2",
            "fullName": "Jennifer Smith",
            "email": "jennifer.s@restaurant.com",
            "phone": "(555) 234-5678",
            "restaurant_id": "restaurant1",
            "restaurant_name": "The Gourmet Kitchen",
            "role": "waiter",
            "position": "Server",
            "pin": "2345",
            "status": "active",
            "hireDate": "2023-01-20",
            "performance": 88,
            "accessLevel": "limited",
            "is_active": True,
            "created_at": "2025-06-10T00:44:26.256238"
        }
    ]

@app.get("/api/restaurants/code/{code}")
async def get_restaurant_by_code(code: str):
    """Get restaurant by code"""
    restaurants = [
        {
            "id": "restaurant1",
            "name": "The Gourmet Kitchen",
            "code": "GK001",
            "logo": "/logos/gourmet-kitchen.png",
            "address": "123 Main Street, Anytown, UK",
            "phone": "(555) 123-4567",
            "email": "info@gourmetkitchen.com",
            "vatRate": 20.0,
            "currency": "GBP",
            "isActive": True,
            "ownerName": "John Smith",
            "businessLicenseNumber": "BL-001",
            "restaurantType": "restaurant",
            "status": "active",
            "created_at": "2025-06-10T00:44:26.256238",
            "updated_at": "2025-06-10T00:44:26.256238"
        },
        {
            "id": "restaurant2",
            "name": "Pasta Paradise",
            "code": "PP002",
            "logo": "/logos/pasta-paradise.png",
            "address": "456 Elm Avenue, Somewhere, UK",
            "phone": "(555) 987-6543",
            "email": "info@pastaparadise.com",
            "vatRate": 20.0,
            "currency": "GBP",
            "isActive": True,
            "ownerName": "Maria Rossi",
            "businessLicenseNumber": "BL-002",
            "restaurantType": "restaurant",
            "status": "active",
            "created_at": "2025-06-10T00:44:26.256238",
            "updated_at": "2025-06-10T00:44:26.256238"
        }
    ]
    
    # Find restaurant by code
    restaurant = next((r for r in restaurants if r["code"] == code), None)
    if not restaurant:
        raise HTTPException(status_code=404, detail="Restaurant not found")
    return restaurant

if __name__ == "__main__":
    import uvicorn
    port = int(os.getenv("PORT", "8005"))
    uvicorn.run(app, host="0.0.0.0", port=port)
