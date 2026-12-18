"""Database configuration. Edit these values to change the database connection."""
from config.settings import DB_POOL_SIZE, DB_TIMEOUT_SECONDS, FILE_PATHS

DATABASE_CONFIG = {
    "engine": "sqlite",
    "database": FILE_PATHS["db_file"],
    "pool_size": DB_POOL_SIZE,
    "timeout": DB_TIMEOUT_SECONDS,
}
