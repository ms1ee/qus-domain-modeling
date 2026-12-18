"""Database connection configuration.

SQLite is the default (and currently only available) database mode.
The MySQL block is kept for documentation and future use.
"""

DATABASE_CONFIG = {
    "mode": "sqlite",
    "sqlite": {
        "file_name": "library.db",
        "timeout_seconds": 10,
        "pool_size": 10,
    },
    "mysql": {  # Reserved for future use; not used while mode is sqlite.
        "host": "localhost",
        "port": 3306,
        "user": "library_user",
        "password": "change_me",
        "database": "library",
        "charset": "utf8mb4",
    },
}
