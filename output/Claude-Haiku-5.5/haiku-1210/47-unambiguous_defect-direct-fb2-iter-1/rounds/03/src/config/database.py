"""Database connection configuration (SQLite is the active mode)."""

from config.settings import DATABASE_FILE, DB_POOL_SIZE, DB_TIMEOUT_SECONDS

DATABASE_CONFIG = {
    "mode": "sqlite",
    "sqlite": {
        "path": DATABASE_FILE,
        "timeout": DB_TIMEOUT_SECONDS,
        "pool_size": DB_POOL_SIZE,
    },
    # Reference only: MySQL is not used because no server or driver is available.
    "mysql": {
        "host": "localhost",
        "port": 3306,
        "user": "library_user",
        "password": "",
        "database": "library",
        "charset": "utf8mb4",
    },
}
