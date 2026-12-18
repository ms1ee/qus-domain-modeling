"""Database configuration. SQLite is the default and only bundled engine."""
import os

from config.settings import DATA_DIR

DATABASE_CONFIG = {
    "engine": "sqlite",
    "sqlite_path": os.path.join(DATA_DIR, "library.db"),
    "pool_size": 5,
    "timeout": 10,
    # Reference only: a MySQL driver is not bundled with this program.
    "mysql": {
        "host": "localhost",
        "port": 3306,
        "user": "library",
        "password": "",
        "database": "library",
    },
}
