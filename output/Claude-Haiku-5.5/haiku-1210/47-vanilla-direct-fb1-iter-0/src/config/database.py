"""Database connection settings."""

import os

from config.settings import FILE_PATHS

DATABASE_CONFIG = {
    "mode": "sqlite",
    "sqlite_path": os.path.join(FILE_PATHS["data_dir"], "library.db"),
    "pool_size": 5,
    "timeout": 10.0,
    # MySQL parameters are kept for future use. No MySQL driver is bundled,
    # so the system always runs on SQLite.
    "mysql": {
        "host": "localhost",
        "port": 3306,
        "user": "library_user",
        "password": "change_me",
        "database": "library",
    },
}
