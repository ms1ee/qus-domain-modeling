"""Database connection configuration.

Edit this file to change the database mode or the SQLite database location.
Only SQLite is supported in this build because no MySQL driver is available.
"""
from config.settings import DB_FILE

DATABASE_MODE = "sqlite"
SQLITE_PATH = DB_FILE
