"""Database configuration reference.

This build uses SQLite by default. The MySQL section is kept as a reference
for deployments that have a MySQL 8.0+ server; it is not used at runtime.
"""

MYSQL_CONFIG = {
    "host": "localhost",
    "port": 3306,
    "user": "library_user",
    "password": "change_me",
    "database": "library",
}

SQLITE_CONFIG = {
    "mode": "sqlite",
    "file": "data/library.db",
}
