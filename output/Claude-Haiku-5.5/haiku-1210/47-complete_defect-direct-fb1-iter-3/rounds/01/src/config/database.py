"""Database connection configuration."""
from config.settings import FILE_PATHS

# SQLite is the active database backend.
SQLITE_DB_PATH = FILE_PATHS["db_file"]

# Connection pool size and lock/busy timeout (seconds).
POOL_SIZE = 5
DB_TIMEOUT_SECONDS = 10

# Reserved for a future MySQL deployment (not used in SQLite mode).
MYSQL_CONFIG = {
    "host": "localhost",
    "port": 3306,
    "user": "library",
    "password": "",
    "database": "library",
}
