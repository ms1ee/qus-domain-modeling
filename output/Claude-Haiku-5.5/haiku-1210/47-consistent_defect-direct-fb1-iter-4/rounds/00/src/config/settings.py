"""Global configuration for the Library Management System."""
import os

BASE_DIR = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
DATA_DIR = os.path.join(BASE_DIR, "data")
LOG_DIR = os.path.join(BASE_DIR, "logs")

FILE_PATHS = {
    "base_dir": BASE_DIR,
    "data_dir": DATA_DIR,
    "db_file": os.path.join(DATA_DIR, "library.db"),
    "backup_dir": os.path.join(DATA_DIR, "backup"),
    "charts_dir": os.path.join(DATA_DIR, "charts"),
    "export_dir": os.path.join(DATA_DIR, "export"),
    "log_dir": LOG_DIR,
    "operation_log": os.path.join(LOG_DIR, "operation.log"),
    "system_log": os.path.join(LOG_DIR, "system.log"),
}

APP_NAME = "Library Management System"
APP_VERSION = "1.0.0"

BORROW_LIMIT_USER = 5
BORROW_LIMIT_ADMIN = 10
MAX_COPIES_PER_USER = 2
LOAN_PERIOD_DAYS = 30
LOW_STOCK_THRESHOLD = 5
DB_POOL_SIZE = 5
DB_TIMEOUT_SECONDS = 10
AUTO_BACKUP_INTERVAL_HOURS = 24
DEFAULT_ADMIN_ID = "admin"
DEFAULT_ADMIN_PASSWORD = "admin123"


def ensure_directories():
    """Create all output directories. Returns True when the directories exist."""
    ok = True
    for key in ("data_dir", "backup_dir", "charts_dir", "export_dir", "log_dir"):
        try:
            os.makedirs(FILE_PATHS[key], exist_ok=True)
        except OSError:
            ok = False
    return ok
