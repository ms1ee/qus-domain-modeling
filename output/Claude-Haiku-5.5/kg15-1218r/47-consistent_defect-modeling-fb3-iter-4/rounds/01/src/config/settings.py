"""Global configuration values and output directory setup."""
import os

PROJECT_ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

_DATA_DIR = os.path.join(PROJECT_ROOT, "data")
_LOG_DIR = os.path.join(PROJECT_ROOT, "logs")

FILE_PATHS = {
    "project_root": PROJECT_ROOT,
    "data_dir": _DATA_DIR,
    "db_file": os.path.join(_DATA_DIR, "library.db"),
    "backup_dir": os.path.join(_DATA_DIR, "backup"),
    "image_dir": os.path.join(_DATA_DIR, "images"),
    "export_dir": os.path.join(_DATA_DIR, "export"),
    "log_dir": _LOG_DIR,
    "operation_log": os.path.join(_LOG_DIR, "operation.log"),
    "system_log": os.path.join(_LOG_DIR, "system.log"),
}

# Circulation rules
MAX_BORROW_REGULAR = 5
MAX_BORROW_ADMIN = 10
MAX_COPIES_PER_USER_PER_BOOK = 2
LOAN_PERIOD_DAYS = 30

# Inventory and maintenance
LOW_STOCK_THRESHOLD = 5
BACKUP_INTERVAL_HOURS = 24

# Database settings
DB_POOL_SIZE = 5
DB_TIMEOUT_SECONDS = 10


def ensure_directories() -> None:
    """Create the output directories used by the system."""
    for key in ("data_dir", "backup_dir", "image_dir", "export_dir", "log_dir"):
        try:
            os.makedirs(FILE_PATHS[key], exist_ok=True)
        except OSError:
            pass


ensure_directories()
