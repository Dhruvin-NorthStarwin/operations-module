#!/usr/bin/env python3
"""
Configuration for Operations Service
"""

import os
from typing import Optional

class OperationsConfig:
    """Operations Service Configuration"""
    
    def __init__(self):
        # Server configuration
        self.PORT = int(os.getenv("PORT", "8005"))
        self.HOST = os.getenv("HOST", "0.0.0.0")
        self.ENVIRONMENT = os.getenv("ENVIRONMENT", "production")
        self.DEBUG = os.getenv("DEBUG", "false").lower() == "true"
        
        # Database configuration
        self.DATABASE_URL = os.getenv(
            "DATABASE_URL",
            "postgresql://postgres:kJHSmCZEqrnogjEKIOkjFnUrHEhxwBXx@yamanote.proxy.rlwy.net:22833/railway"
        )
        
        # Features
        self.ENABLE_INVENTORY = os.getenv("ENABLE_INVENTORY", "true").lower() == "true"
        self.ENABLE_TABLES = os.getenv("ENABLE_TABLES", "false").lower() == "true"
        self.ENABLE_EPOS = os.getenv("ENABLE_EPOS", "false").lower() == "true"
        self.ENABLE_MENU = os.getenv("ENABLE_MENU", "false").lower() == "true"
        
        # CORS
        cors_origins = os.getenv("CORS_ORIGINS", "http://localhost:5175,http://localhost:3000")
        self.CORS_ORIGINS = cors_origins.split(",") if cors_origins else ["*"]

# Global config instance
config = OperationsConfig()
