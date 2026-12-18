"""Database connection parameters (edit values in config/settings.py)."""
from config.settings import DB_MODE, DB_PATH, DB_POOL_SIZE, DB_TIMEOUT_SECONDS

DATABASE_CONFIG = {
    "mode": DB_MODE,
    "path": DB_PATH,
    "pool_size": DB_POOL_SIZE,
    "timeout": DB_TIMEOUT_SECONDS,
}
