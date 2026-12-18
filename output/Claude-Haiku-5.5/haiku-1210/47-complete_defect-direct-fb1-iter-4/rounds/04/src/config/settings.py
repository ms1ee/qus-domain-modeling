"""Central configuration for the library management system.

All relative paths are resolved against the working directory, which is the
parent directory of src/ (where the data/, logs/ and config folders live).
"""

import os

APP_NAME = "Library Management System"
APP_VERSION = "1.0.0"

DATABASE_SETTINGS = {
    "mode": "sqlite",
    "sqlite_path": os.path.join("data", "library.db"),
}

FILE_PATHS = {
    "data_dir": "data",
    "log_dir": "logs",
    "log_file": os.path.join("logs", "system.log"),
    "charts_dir": os.path.join("data", "charts"),
    "backup_dir": os.path.join("data", "backup"),
    "export_dir": os.path.join("data", "export"),
    "sample_data": os.path.join("data", "sample_data.json"),
}

# Circulation rules
LOAN_PERIOD_DAYS = 30
MAX_BORROW_LIMIT = 5
LOW_STOCK_THRESHOLD = 3

# Database connection pool / locking
DB_POOL_SIZE = 5
DB_TIMEOUT_SECONDS = 10

# Backup
AUTO_BACKUP_INTERVAL_SECONDS = 24 * 60 * 60

# Accounts
DEFAULT_ADMIN_ID = "admin"
DEFAULT_ADMIN_PASSWORD = "admin123"
DEFAULT_IMPORT_PASSWORD = "ChangeMe123"


def _create_output_directories():
    """Create the data, log, chart, backup and export directories at startup."""
    for key in ("data_dir", "log_dir", "charts_dir", "backup_dir", "export_dir"):
        try:
            os.makedirs(FILE_PATHS[key], exist_ok=True)
        except OSError:
            # Read-only or unavailable location: features report errors when used.
            pass


_create_output_directories()
