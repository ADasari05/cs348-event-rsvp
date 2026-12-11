import os
from dotenv import load_dotenv

# Load variables from .env if present
load_dotenv()

class Config:
    SECRET_KEY = os.environ.get("SECRET_KEY", "dev-secret-key-change-in-production")
    
    # Retrieve Database URL or default to local PostgreSQL
    raw_db_url = os.environ.get(
        "DATABASE_URL", 
        "postgresql://postgres:postgres@localhost:5432/hello_world_db"
    )
    
    # Normalize PostgreSQL URI to psycopg2 so SQLAlchemy 2.1 uses psycopg2-binary
    if raw_db_url.startswith("postgres://"):
        raw_db_url = raw_db_url.replace("postgres://", "postgresql+psycopg2://", 1)
    elif raw_db_url.startswith("postgresql://"):
        raw_db_url = raw_db_url.replace("postgresql://", "postgresql+psycopg2://", 1)
        
    SQLALCHEMY_DATABASE_URI = raw_db_url
    SQLALCHEMY_TRACK_MODIFICATIONS = False
    SQLALCHEMY_ENGINE_OPTIONS = {
        "pool_pre_ping": True,  # Verify connection health before executing queries
        "pool_recycle": 300     # Recycle connections every 5 minutes
    }

    # Upload configuration for optional event pictures (4 MB DB storage cap)
    MAX_CONTENT_LENGTH = 4 * 1024 * 1024

    # Session cookie security
    SESSION_COOKIE_HTTPONLY = True
    SESSION_COOKIE_SAMESITE = "Lax"
    SESSION_COOKIE_SECURE = os.environ.get("FLASK_ENV", "development") == "production"
