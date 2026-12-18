"""Application-wide configuration constants and path helpers."""
import os

BASE_DIR = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
DATA_DIR = os.path.join(BASE_DIR, "data")
CHARTS_DIR = os.path.join(DATA_DIR, "charts")
BACKUP_DIR = os.path.join(DATA_DIR, "backup")
LOG_DIR = os.path.join(BASE_DIR, "logs")
DATABASE_PATH = os.path.join(DATA_DIR, "library.db")

FILE_PATHS = {
    "base_dir": BASE_DIR,
    "data_dir": DATA_DIR,
    "charts_dir": CHARTS_DIR,
    "backup_dir": BACKUP_DIR,
    "log_dir": LOG_DIR,
    "operation_log": os.path.join(LOG_DIR, "operation.log"),
    "system_log": os.path.join(LOG_DIR, "system.log"),
    "database": DATABASE_PATH,
}

DB_MODE_SQLITE = "sqlite"
DB_POOL_SIZE = 5
DB_TIMEOUT_SECONDS = 10

REGULAR_BORROW_LIMIT = 5
ADMIN_BORROW_LIMIT = 10
SAME_BOOK_BORROW_LIMIT = 2
LOAN_PERIOD_DAYS = 30
LOW_STOCK_THRESHOLD = 5
MAX_RESERVATION_QUEUE = 10

AUTO_BACKUP_INTERVAL_SECONDS = 24 * 60 * 60
BACKUP_KEEP_COUNT = 10


def ensure_directories():
    """Create the data, backup, chart and log directories if they are missing."""
    for path in (DATA_DIR, CHARTS_DIR, BACKUP_DIR, LOG_DIR):
        try:
            os.makedirs(path, exist_ok=True)
        except OSError as exc:
            print(f"Warning: could not create directory {path}: {exc}")


ensure_directories()
