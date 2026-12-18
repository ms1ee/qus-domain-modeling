"""Application-wide constants and output directory locations."""
import os

APP_NAME = "Library Management System"
APP_VERSION = "1.0.0"

SRC_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
ROOT_DIR = os.path.dirname(SRC_DIR)

DATA_DIR = os.path.join(ROOT_DIR, "data")
BACKUP_DIR = os.path.join(DATA_DIR, "backup")
CHART_DIR = os.path.join(DATA_DIR, "charts")
EXPORT_DIR = os.path.join(DATA_DIR, "export")
LOG_DIR = os.path.join(ROOT_DIR, "logs")
DATABASE_FILE = os.path.join(DATA_DIR, "library.db")

FILE_PATHS = {
    "root_dir": ROOT_DIR,
    "data_dir": DATA_DIR,
    "backup_dir": BACKUP_DIR,
    "chart_dir": CHART_DIR,
    "export_dir": EXPORT_DIR,
    "log_dir": LOG_DIR,
    "operation_log": os.path.join(LOG_DIR, "operation.log"),
    "system_log": os.path.join(LOG_DIR, "system.log"),
    "database_file": DATABASE_FILE,
}

LOAN_DAYS = 30
MAX_BORROW_REGULAR = 5
MAX_BORROW_ADMIN = 10
MAX_COPIES_PER_BOOK = 2
LOW_STOCK_THRESHOLD = 5
BACKUP_INTERVAL_HOURS = 24
DB_POOL_SIZE = 5


def ensure_directories() -> bool:
    """Create all output directories. Returns False if any could not be created."""
    ok = True
    for key in ("data_dir", "backup_dir", "chart_dir", "export_dir", "log_dir"):
        try:
            os.makedirs(FILE_PATHS[key], exist_ok=True)
        except OSError as exc:
            ok = False
            print(f"Warning: cannot create directory {FILE_PATHS[key]}: {exc}")
    return ok
