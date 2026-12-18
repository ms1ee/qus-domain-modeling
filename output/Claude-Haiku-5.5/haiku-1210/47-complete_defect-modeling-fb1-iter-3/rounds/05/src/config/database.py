"""Database connection configuration.

SQLite is the active backend. The MySQL section is reserved for future use
and is not used by this build because no MySQL server is available.
"""
from config.settings import FILE_PATHS

DATABASE_CONFIG = {
    "mode": "sqlite",
    "sqlite": {
        "path": FILE_PATHS["db_file"],
        "timeout": 10,
    },
    "mysql": {
        "host": "localhost",
        "port": 3306,
        "user": "library_user",
        "password": "",
        "database": "library",
    },
}
