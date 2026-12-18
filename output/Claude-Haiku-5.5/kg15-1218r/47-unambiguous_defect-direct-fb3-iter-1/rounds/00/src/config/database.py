"""Database configuration.

SQLite is the active database mode. The MySQL settings are kept for reference
so that the deployment section of the PRD can be followed when a MySQL driver
is available.
"""

from config.settings import DB_POOL_SIZE, FILE_PATHS

DATABASE_MODE = "sqlite"

SQLITE_CONFIG = {
    "database": FILE_PATHS["db_file"],
    "timeout": 10,
    "pool_size": DB_POOL_SIZE,
}

MYSQL_CONFIG = {
    "host": "localhost",
    "port": 3306,
    "user": "library_user",
    "password": "change_me",
    "database": "library_management",
    "charset": "utf8mb4",
}
