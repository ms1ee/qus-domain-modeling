"""Database connection configuration. Edit this file to change connection parameters."""
from config.settings import DB_PATH

DATABASE_CONFIG = {
    "mode": "sqlite",
    "sqlite": {
        "path": DB_PATH,
        "timeout": 10,
    },
    # MySQL settings are kept for future use; the default build uses SQLite.
    "mysql": {
        "host": "localhost",
        "port": 3306,
        "user": "library_user",
        "password": "",
        "database": "library_db",
        "charset": "utf8mb4",
    },
}
