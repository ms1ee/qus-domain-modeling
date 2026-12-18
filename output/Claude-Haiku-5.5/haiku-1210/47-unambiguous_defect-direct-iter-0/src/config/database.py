"""Database connection parameters.

SQLite is the active backend. The MySQL block is informational only; the
standard library has no MySQL driver, so it is not used at runtime.
"""
from config.settings import FILE_PATHS

DATABASE_MODE = "sqlite"
SQLITE_DB_PATH = FILE_PATHS["db_file"]

MYSQL_CONFIG = {
    "host": "localhost",
    "port": 3306,
    "user": "library_user",
    "password": "",
    "database": "library",
}
