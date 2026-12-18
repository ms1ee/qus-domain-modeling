"""Database connection configuration (SQLite file location)."""

import os

from config.settings import DATA_DIR

SQLITE_DB_PATH = os.path.join(DATA_DIR, "library.db")

DB_CONFIG = {
    "mode": "sqlite",
    "sqlite_path": SQLITE_DB_PATH,
    "timeout": 10,
}
