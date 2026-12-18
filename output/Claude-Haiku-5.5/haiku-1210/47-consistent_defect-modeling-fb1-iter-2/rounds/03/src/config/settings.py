"""Global configuration settings for the library management system."""
import os

SRC_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
PROJECT_ROOT = os.path.dirname(SRC_DIR)

DATA_DIR = os.path.join(PROJECT_ROOT, "data")
LOG_DIR = os.path.join(PROJECT_ROOT, "logs")
BACKUP_DIR = os.path.join(DATA_DIR, "backup")
CHARTS_DIR = os.path.join(DATA_DIR, "charts")
DB_PATH = os.path.join(DATA_DIR, "library.db")

FILE_PATHS = {
    "project_root": PROJECT_ROOT,
    "data_dir": DATA_DIR,
    "log_dir": LOG_DIR,
    "backup_dir": BACKUP_DIR,
    "charts_dir": CHARTS_DIR,
    "db_path": DB_PATH,
    "operation_log": os.path.join(LOG_DIR, "operation.log"),
    "system_log": os.path.join(LOG_DIR, "system.log"),
}

MAX_BORROW_REGULAR = 5
MAX_BORROW_ADMIN = 10
MAX_SAME_BOOK_BORROW = 2
LOAN_PERIOD_DAYS = 30
LOW_STOCK_THRESHOLD = 5
BACKUP_INTERVAL_HOURS = 24
DB_POOL_SIZE = 5


def ensure_directories():
    """Create the output directories used by the system (failures are ignored)."""
    for key in ("data_dir", "log_dir", "backup_dir", "charts_dir"):
        try:
            os.makedirs(FILE_PATHS[key], exist_ok=True)
        except OSError:
            pass
