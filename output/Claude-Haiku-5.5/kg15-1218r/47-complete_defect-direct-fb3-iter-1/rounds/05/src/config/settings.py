"""Application-wide configuration settings."""
import os

APP_NAME = "Library Management System"
APP_VERSION = "1.0.0"

# SQLite database file, relative to the project root (the parent of src/).
DATABASE_PATH = os.path.join("data", "library.db")
DB_POOL_SIZE = 5
DB_TIMEOUT_SECONDS = 10

# Circulation rules
LOAN_PERIOD_DAYS = 30
MAX_BORROW_LIMIT = 3
LOW_STOCK_THRESHOLD = 3

# Automatic backup interval (one day)
BACKUP_INTERVAL_SECONDS = 24 * 60 * 60

# Default administrator created on first start when no administrator exists
DEFAULT_ADMIN_ID = "admin"
DEFAULT_ADMIN_NAME = "Administrator"
DEFAULT_ADMIN_PASSWORD = "admin123"

FILE_PATHS = {
    "data_dir": "data",
    "log_dir": "logs",
    "log_file": os.path.join("logs", "system.log"),
    "charts_dir": os.path.join("data", "charts"),
    "backup_dir": os.path.join("data", "backup"),
    "export_dir": os.path.join("data", "export"),
    "sample_data": os.path.join("data", "sample_data.json"),
}


def ensure_directories():
    """Create the output directories used by the system."""
    for key in ("data_dir", "log_dir", "charts_dir", "backup_dir", "export_dir"):
        try:
            os.makedirs(FILE_PATHS[key], exist_ok=True)
        except OSError:
            pass
