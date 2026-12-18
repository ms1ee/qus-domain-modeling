"""Database connection parameters.

SQLite is the active database mode. The MySQL block is kept for reference only
and is not used because no MySQL server is available in this environment.
"""
from config.settings import FILE_PATHS

DATABASE_CONFIG = {
    "engine": "sqlite",
    "database_file": FILE_PATHS["database_file"],
    "timeout": 10,
    "pool_size": 5,
    "mysql": {
        "host": "localhost",
        "port": 3306,
        "user": "library_user",
        "password": "change_me",
        "database": "library",
    },
}
