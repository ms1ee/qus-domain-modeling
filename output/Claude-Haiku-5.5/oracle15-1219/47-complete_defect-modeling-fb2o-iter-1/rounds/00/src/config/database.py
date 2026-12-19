"""Database configuration. SQLite is used by default (no MySQL server is available)."""
from config.settings import FILE_PATHS

DATABASE_CONFIG = {
    "mode": "sqlite",
    "db_file": FILE_PATHS["db_file"],
    "pool_size": 5,
    "timeout": 10.0,
}
