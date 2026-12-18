"""Database configuration. SQLite is the default and only usable mode in this build."""
from config.settings import FILE_PATHS

DATABASE_MODE = "sqlite"
SQLITE_DB_PATH = FILE_PATHS["db_file"]

# Reserved for a future MySQL 8.0+ deployment. Not used in SQLite mode.
MYSQL_CONFIG = {
    "host": "localhost",
    "port": 3306,
    "user": "library_user",
    "password": "",
    "database": "library",
}
