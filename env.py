#!/usr/bin/env python3
"""
Environment Configuration for Operations Service
Handles all environment variables with secure defaults and validation
"""

import os
import logging
from typing import Optional, Dict, Any
from urllib.parse import urlparse

# Configure logging
logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)

class OperationsServiceConfig:
    """Operations Service Environment Configuration"""
    
    def __init__(self):
        """Initialize configuration with environment variables"""
        
        # ===========================================
        # SERVER CONFIGURATION
        # ===========================================
        
        # Railway provides PORT dynamically
        self.PORT = int(os.getenv("PORT", "8002"))
        self.HOST = os.getenv("HOST", "0.0.0.0")
        self.ENVIRONMENT = os.getenv("ENVIRONMENT", "production")
        self.DEBUG = os.getenv("DEBUG", "false").lower() == "true"
        
        # ===========================================
        # DATABASE CONFIGURATION
        # ===========================================
        
        # Railway Database URL (primary)
        self.DATABASE_URL = os.getenv(
            "DATABASE_URL",
            "postgresql://postgres:kJHSmCZEqrnogjEKIOkjFnUrHEhxwBXx@yamanote.proxy.rlwy.net:22833/railway"
        )
        
        # Sanitize DATABASE_URL
        self.DATABASE_URL = self._sanitize_database_url(self.DATABASE_URL)
        
        # Database pool settings
        self.DB_POOL_SIZE = int(os.getenv("DB_POOL_SIZE", "5"))
        self.DB_MAX_OVERFLOW = int(os.getenv("DB_MAX_OVERFLOW", "10"))
        
        # ===========================================
        # CORS CONFIGURATION
        # ===========================================
        
        self.ALLOWED_ORIGINS = os.getenv(
            "ALLOWED_ORIGINS",
            "http://localhost:5175,http://localhost:5176,http://localhost:3000"
        ).split(",")
        
        # Add Railway frontend URL if in production
        if self.ENVIRONMENT == "production":
            self.ALLOWED_ORIGINS.extend([
                "https://*.railway.app",
                "https://*.up.railway.app"
            ])
        
        # ===========================================
        # INVENTORY CONFIGURATION
        # ===========================================
        
        self.LOW_STOCK_THRESHOLD = float(os.getenv("LOW_STOCK_THRESHOLD", "10.0"))
        self.CRITICAL_STOCK_THRESHOLD = float(os.getenv("CRITICAL_STOCK_THRESHOLD", "5.0"))
        self.AUTO_REORDER_ENABLED = os.getenv("AUTO_REORDER_ENABLED", "false").lower() == "true"
        self.DEFAULT_REORDER_QUANTITY = int(os.getenv("DEFAULT_REORDER_QUANTITY", "100"))
        
        # ===========================================
        # TABLE MANAGEMENT CONFIGURATION
        # ===========================================
        
        self.DEFAULT_TABLE_CAPACITY = int(os.getenv("DEFAULT_TABLE_CAPACITY", "4"))
        self.MAX_RESERVATION_ADVANCE_DAYS = int(os.getenv("MAX_RESERVATION_ADVANCE_DAYS", "30"))
        self.TABLE_TURNOVER_TIME = int(os.getenv("TABLE_TURNOVER_TIME", "90"))  # minutes
        
        # ===========================================
        # EPOS CONFIGURATION
        # ===========================================
        
        self.ENABLE_PAYMENT_PROCESSING = os.getenv("ENABLE_PAYMENT_PROCESSING", "true").lower() == "true"
        self.DEFAULT_TAX_RATE = float(os.getenv("DEFAULT_TAX_RATE", "0.20"))  # 20%
        self.SERVICE_CHARGE_RATE = float(os.getenv("SERVICE_CHARGE_RATE", "0.125"))  # 12.5%
        self.RECEIPT_PRINTER_ENABLED = os.getenv("RECEIPT_PRINTER_ENABLED", "true").lower() == "true"
        
        # ===========================================
        # MENU MANAGEMENT CONFIGURATION
        # ===========================================
        
        self.ENABLE_SEASONAL_MENU = os.getenv("ENABLE_SEASONAL_MENU", "true").lower() == "true"
        self.AUTO_DISABLE_OUT_OF_STOCK = os.getenv("AUTO_DISABLE_OUT_OF_STOCK", "true").lower() == "true"
        self.MENU_CACHE_TTL = int(os.getenv("MENU_CACHE_TTL", "3600"))  # 1 hour
        
        # ===========================================
        # EXTERNAL SERVICES
        # ===========================================
        
        self.AUTH_SERVICE_URL = os.getenv("AUTH_SERVICE_URL", "https://auth-service-production-d31d.up.railway.app")
        self.ANALYTICS_SERVICE_URL = os.getenv("ANALYTICS_SERVICE_URL", "https://analytics-production-0a14.up.railway.app")
        self.STAFF_SERVICE_URL = os.getenv("STAFF_SERVICE_URL", "https://staff-production-1fdd.up.railway.app")
        
        # Development overrides
        if self.ENVIRONMENT == "development":
            self.AUTH_SERVICE_URL = os.getenv("AUTH_SERVICE_URL", "http://localhost:8005")
            self.ANALYTICS_SERVICE_URL = os.getenv("ANALYTICS_SERVICE_URL", "http://localhost:8001")
            self.STAFF_SERVICE_URL = os.getenv("STAFF_SERVICE_URL", "http://localhost:8003")
        
        # ===========================================
        # SECURITY CONFIGURATION
        # ===========================================
        
        self.JWT_SECRET_KEY = os.getenv("JWT_SECRET_KEY", "RestroManage-Operations-Service-Secret-2025")
        self.JWT_ALGORITHM = os.getenv("JWT_ALGORITHM", "HS256")
        
        # ===========================================
        # PAYMENT INTEGRATION
        # ===========================================
        
        self.STRIPE_PUBLIC_KEY = os.getenv("STRIPE_PUBLIC_KEY", "")
        self.STRIPE_SECRET_KEY = os.getenv("STRIPE_SECRET_KEY", "")
        self.PAYMENT_WEBHOOK_SECRET = os.getenv("PAYMENT_WEBHOOK_SECRET", "")
        
        # ===========================================
        # PRINTER CONFIGURATION
        # ===========================================
        
        self.KITCHEN_PRINTER_URL = os.getenv("KITCHEN_PRINTER_URL", "")
        self.BAR_PRINTER_URL = os.getenv("BAR_PRINTER_URL", "")
        self.RECEIPT_PRINTER_URL = os.getenv("RECEIPT_PRINTER_URL", "")
        
        # ===========================================
        # LOGGING & MONITORING
        # ===========================================
        
        self.LOG_LEVEL = os.getenv("LOG_LEVEL", "INFO")
        self.ENABLE_REQUEST_LOGGING = os.getenv("ENABLE_REQUEST_LOGGING", "true").lower() == "true"
        self.ENABLE_TRANSACTION_LOGGING = os.getenv("ENABLE_TRANSACTION_LOGGING", "true").lower() == "true"
        
        # ===========================================
        # VALIDATE CONFIGURATION
        # ===========================================
        
        self._validate_config()
        self._log_config()
    
    def _sanitize_database_url(self, url: str) -> str:
        """Sanitize database URL to fix common issues"""
        if not url:
            raise ValueError("DATABASE_URL is required")
        
        # Remove quotes and whitespace
        url = url.strip().strip("\"'")
        
        # Fix Railway PORT variable issues
        if ":PORT/" in url:
            url = url.replace(":PORT/", ":22833/")
        
        # Validate URL format
        try:
            parsed = urlparse(url)
            if not all([parsed.scheme, parsed.hostname, parsed.username]):
                raise ValueError("Invalid database URL format")
        except Exception as e:
            logger.error(f"Database URL validation failed: {e}")
            raise
        
        return url
    
    def _validate_config(self):
        """Validate critical configuration values"""
        
        # Validate database URL
        if not self.DATABASE_URL:
            raise ValueError("DATABASE_URL is required")
        
        # Validate port
        if not (1 <= self.PORT <= 65535):
            raise ValueError(f"Invalid port number: {self.PORT}")
        
        # Validate stock thresholds
        if self.LOW_STOCK_THRESHOLD <= 0:
            raise ValueError("LOW_STOCK_THRESHOLD must be positive")
        
        if self.CRITICAL_STOCK_THRESHOLD <= 0:
            raise ValueError("CRITICAL_STOCK_THRESHOLD must be positive")
        
        if self.CRITICAL_STOCK_THRESHOLD >= self.LOW_STOCK_THRESHOLD:
            raise ValueError("CRITICAL_STOCK_THRESHOLD must be less than LOW_STOCK_THRESHOLD")
        
        # Validate tax rates
        if not (0 <= self.DEFAULT_TAX_RATE <= 1):
            raise ValueError("DEFAULT_TAX_RATE must be between 0 and 1")
        
        if not (0 <= self.SERVICE_CHARGE_RATE <= 1):
            raise ValueError("SERVICE_CHARGE_RATE must be between 0 and 1")
        
        # Validate table configuration
        if self.DEFAULT_TABLE_CAPACITY <= 0:
            raise ValueError("DEFAULT_TABLE_CAPACITY must be positive")
        
        if self.TABLE_TURNOVER_TIME <= 0:
            raise ValueError("TABLE_TURNOVER_TIME must be positive")
    
    def _log_config(self):
        """Log configuration (without sensitive data)"""
        
        if self.DEBUG or self.LOG_LEVEL == "DEBUG":
            parsed_db = urlparse(self.DATABASE_URL)
            logger.info("🔧 Operations Service Configuration:")
            logger.info(f"   Environment: {self.ENVIRONMENT}")
            logger.info(f"   Port: {self.PORT}")
            logger.info(f"   Debug: {self.DEBUG}")
            logger.info(f"   Database: {parsed_db.scheme}://{parsed_db.username}@{parsed_db.hostname}:{parsed_db.port}/{parsed_db.path.lstrip('/')}")
            logger.info(f"   Low Stock Threshold: {self.LOW_STOCK_THRESHOLD}")
            logger.info(f"   Critical Stock Threshold: {self.CRITICAL_STOCK_THRESHOLD}")
            logger.info(f"   Auto Reorder: {'Enabled' if self.AUTO_REORDER_ENABLED else 'Disabled'}")
            logger.info(f"   Tax Rate: {self.DEFAULT_TAX_RATE * 100}%")
            logger.info(f"   Service Charge: {self.SERVICE_CHARGE_RATE * 100}%")
            logger.info(f"   Table Capacity: {self.DEFAULT_TABLE_CAPACITY}")
            logger.info(f"   Payment Processing: {'Enabled' if self.ENABLE_PAYMENT_PROCESSING else 'Disabled'}")
    
    def get_database_config(self) -> Dict[str, Any]:
        """Get database configuration"""
        return {
            "url": self.DATABASE_URL,
            "pool_size": self.DB_POOL_SIZE,
            "max_overflow": self.DB_MAX_OVERFLOW,
            "pool_timeout": 30,
            "pool_recycle": 3600,
            "echo": self.DEBUG
        }
    
    def get_cors_config(self) -> Dict[str, Any]:
        """Get CORS configuration"""
        return {
            "allow_origins": self.ALLOWED_ORIGINS,
            "allow_credentials": True,
            "allow_methods": ["GET", "POST", "PUT", "DELETE", "PATCH"],
            "allow_headers": ["*"]
        }
    
    def get_inventory_config(self) -> Dict[str, Any]:
        """Get inventory management configuration"""
        return {
            "low_stock_threshold": self.LOW_STOCK_THRESHOLD,
            "critical_stock_threshold": self.CRITICAL_STOCK_THRESHOLD,
            "auto_reorder_enabled": self.AUTO_REORDER_ENABLED,
            "default_reorder_quantity": self.DEFAULT_REORDER_QUANTITY
        }
    
    def get_payment_config(self) -> Dict[str, Any]:
        """Get payment configuration (without secrets)"""
        return {
            "enabled": self.ENABLE_PAYMENT_PROCESSING,
            "tax_rate": self.DEFAULT_TAX_RATE,
            "service_charge_rate": self.SERVICE_CHARGE_RATE,
            "stripe_configured": bool(self.STRIPE_PUBLIC_KEY and self.STRIPE_SECRET_KEY)
        }

# Create global config instance
config = OperationsServiceConfig()

# Export commonly used values
PORT = config.PORT
HOST = config.HOST
DATABASE_URL = config.DATABASE_URL
ENVIRONMENT = config.ENVIRONMENT
DEBUG = config.DEBUG
ALLOWED_ORIGINS = config.ALLOWED_ORIGINS
JWT_SECRET_KEY = config.JWT_SECRET_KEY
LOW_STOCK_THRESHOLD = config.LOW_STOCK_THRESHOLD
DEFAULT_TAX_RATE = config.DEFAULT_TAX_RATE

# Export config object
__all__ = [
    "config",
    "PORT",
    "HOST",
    "DATABASE_URL",
    "ENVIRONMENT",
    "DEBUG",
    "ALLOWED_ORIGINS",
    "JWT_SECRET_KEY",
    "LOW_STOCK_THRESHOLD",
    "DEFAULT_TAX_RATE"
]
