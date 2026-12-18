"""Database connection settings."""
from config.settings import DATABASE_FILE, DB_POOL_SIZE

DATABASE_CONFIG = {
    "engine": "sqlite",
    "sqlite_path": DATABASE_FILE,
    "pool_size": DB_POOL_SIZE,
    "timeout": 10,
}
