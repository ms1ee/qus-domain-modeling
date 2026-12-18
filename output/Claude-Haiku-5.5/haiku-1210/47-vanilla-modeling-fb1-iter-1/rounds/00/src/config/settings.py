"""Application-wide configuration settings."""
import os

SRC_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
PROJECT_ROOT = os.path.dirname(SRC_DIR)
DATA_DIR = os.path.join(PROJECT_ROOT, "data")
LOG_DIR = os.path.join(PROJECT_ROOT, "logs")

FILE_PATHS = {
    "project_root": PROJECT_ROOT,
    "data_dir": DATA_DIR,
    "database": os.path.join(DATA_DIR, "library.db"),
    "charts_dir": os.path.join(DATA_DIR, "charts"),
    "backup_dir": os.path.join(DATA_DIR, "backup"),
    "export_dir": os.path.join(DATA_DIR, "export"),
    "log_dir": LOG_DIR,
    "log_file": os.path.join(LOG_DIR, "system.log"),
}

APP_NAME = "Library Management System"
APP_VERSION = "1.0.0"

LOAN_PERIOD_DAYS = 30
MAX_BORROW_USER = 5
MAX_BORROW_ADMIN = 10
LOW_STOCK_THRESHOLD = 3
MAX_RESERVATIONS_PER_BOOK = 10
BACKUP_INTERVAL_SECONDS = 24 * 60 * 60
CHART_RETENTION_DAYS = 30
DB_POOL_SIZE = 5
DB_TIMEOUT_SECONDS = 10


def ensure_directories() -> bool:
    """Create the output directories. Returns False if any could not be created."""
    ok = True
    for key in ("data_dir", "charts_dir", "backup_dir", "export_dir", "log_dir"):
        try:
            os.makedirs(FILE_PATHS[key], exist_ok=True)
        except OSError as exc:
            ok = False
            print(f"Warning: cannot create directory {FILE_PATHS[key]}: {exc}")
    return ok
