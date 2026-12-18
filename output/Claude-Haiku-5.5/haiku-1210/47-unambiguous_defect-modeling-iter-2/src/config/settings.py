"""Application-wide configuration values and directory helpers."""
import os

SRC_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
ROOT_DIR = os.path.dirname(SRC_DIR)

APP_NAME = "Library Management System"
APP_VERSION = "1.0.0"

DATA_DIR = os.path.join(ROOT_DIR, "data")
CHARTS_DIR = os.path.join(DATA_DIR, "charts")
BACKUP_DIR = os.path.join(DATA_DIR, "backup")
EXPORT_DIR = os.path.join(DATA_DIR, "export")
LOG_DIR = os.path.join(ROOT_DIR, "logs")
LOG_FILE = os.path.join(LOG_DIR, "system.log")
DB_PATH = os.path.join(DATA_DIR, "library.db")

FILE_PATHS = {
    "log_dir": LOG_DIR,
    "log_file": LOG_FILE,
    "data_dir": DATA_DIR,
    "charts_dir": CHARTS_DIR,
    "backup_dir": BACKUP_DIR,
    "export_dir": EXPORT_DIR,
    "db_path": DB_PATH,
}

DB_MODE = "sqlite"
DB_TIMEOUT_SECONDS = 10.0
DB_POOL_SIZE = 5

DEFAULT_ADMIN_ID = "admin"
DEFAULT_ADMIN_PASSWORD = "admin123"
DEFAULT_ADMIN_NAME = "Administrator"

BORROW_LIMITS = {"user": 5, "admin": 10}
LOAN_PERIOD_DAYS = 30
LOW_STOCK_THRESHOLD = 3
AUTO_BACKUP_INTERVAL_SECONDS = 24 * 60 * 60

STUDENT_ID_MIN_LENGTH = 4
STUDENT_ID_MAX_LENGTH = 10
PASSWORD_MIN_LENGTH = 6
PASSWORD_MAX_LENGTH = 20


def ensure_directories() -> None:
    """Create the output directories used by the system (failures are ignored)."""
    for path in (DATA_DIR, CHARTS_DIR, BACKUP_DIR, EXPORT_DIR, LOG_DIR):
        try:
            os.makedirs(path, exist_ok=True)
        except OSError:
            pass
