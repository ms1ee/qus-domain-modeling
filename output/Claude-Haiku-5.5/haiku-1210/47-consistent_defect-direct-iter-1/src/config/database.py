"""Database connection settings.

The default engine is SQLite (standard library). MySQL drivers are not bundled
with this program, so the MySQL section is informational only.
"""

import os

from config.settings import DATA_DIR

DATABASE_CONFIG = {
    "engine": "sqlite",
    "sqlite_path": os.path.join(DATA_DIR, "library.db"),
    "pool_size": 5,
    "busy_timeout_seconds": 10.0,
}
