"""Database connection configuration."""
from config.settings import FILE_PATHS

DATABASE_CONFIG = {
    "mode": "sqlite",
    "sqlite_path": FILE_PATHS["database_file"],
    "pool_size": 5,
    "busy_timeout_seconds": 10,
}
