"""Global configuration settings for the library management system."""
import os

SRC_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
PROJECT_ROOT = os.path.dirname(SRC_DIR)

_DATA_DIR = os.path.join(PROJECT_ROOT, "data")
_LOG_DIR = os.path.join(PROJECT_ROOT, "logs")

FILE_PATHS = {
    "project_root": PROJECT_ROOT,
    "data_dir": _DATA_DIR,
    "db_file": os.path.join(_DATA_DIR, "library.db"),
    "charts_dir": os.path.join(_DATA_DIR, "charts"),
    "backup_dir": os.path.join(_DATA_DIR, "backup"),
    "export_dir": os.path.join(_DATA_DIR, "export"),
    "log_dir": _LOG_DIR,
    "log_file": os.path.join(_LOG_DIR, "system.log"),
}

# Circulation rules
LOAN_PERIOD_DAYS = 30
MAX_BORROW_LIMIT = 10
LOW_STOCK_THRESHOLD = 3

# Backup and database settings
AUTO_BACKUP_INTERVAL_SECONDS = 24 * 60 * 60
DB_POOL_SIZE = 5
DB_TIMEOUT_SECONDS = 10.0


def ensure_directories():
    """Create the output directories used by the system (failures are ignored here)."""
    for key in ("data_dir", "charts_dir", "backup_dir", "export_dir", "log_dir"):
        try:
            os.makedirs(FILE_PATHS[key], exist_ok=True)
        except OSError:
            pass


ensure_directories()
