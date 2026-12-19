"""Global configuration for the library management system."""
import os

SRC_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
PROJECT_ROOT = os.path.dirname(SRC_DIR)
DATA_DIR = os.path.join(PROJECT_ROOT, "data")
LOG_DIR = os.path.join(PROJECT_ROOT, "logs")

FILE_PATHS = {
    "project_root": PROJECT_ROOT,
    "data_dir": DATA_DIR,
    "log_dir": LOG_DIR,
    "backup_dir": os.path.join(DATA_DIR, "backup"),
    "chart_dir": os.path.join(DATA_DIR, "charts"),
    "export_dir": os.path.join(DATA_DIR, "export"),
    "sqlite_db": os.path.join(DATA_DIR, "library.db"),
    "operation_log": os.path.join(LOG_DIR, "operation.log"),
    "system_log": os.path.join(LOG_DIR, "system.log"),
}

# Circulation rules
BORROW_LIMIT_USER = 5
BORROW_LIMIT_ADMIN = 10
MAX_COPIES_PER_BOOK = 2
LOAN_PERIOD_DAYS = 30
LOW_STOCK_THRESHOLD = 5

# Backup and database settings
BACKUP_INTERVAL_SECONDS = 24 * 60 * 60
DB_POOL_SIZE = 5

# Default administrator created on first start-up
DEFAULT_ADMIN_ID = "admin"
DEFAULT_ADMIN_PASSWORD = "admin123"

APP_VERSION = "1.0"


def ensure_directories():
    """Create the output directories. Returns False if any directory could not be created."""
    success = True
    for key in ("data_dir", "log_dir", "backup_dir", "chart_dir", "export_dir"):
        try:
            os.makedirs(FILE_PATHS[key], exist_ok=True)
        except OSError:
            success = False
    return success


ensure_directories()
