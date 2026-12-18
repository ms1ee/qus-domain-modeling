"""Database connection settings.

SQLite is the active backend. MYSQL_CONFIG documents the parameters that would be
used for a MySQL 8.0+ deployment; no MySQL driver is bundled with this program.
"""

from config.settings import FILE_PATHS

SQLITE_DB_PATH = FILE_PATHS["database_file"]

MYSQL_CONFIG = {
    "host": "localhost",
    "port": 3306,
    "user": "library_user",
    "password": "change_me",
    "database": "library",
    "charset": "utf8mb4",
}
