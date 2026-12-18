"""Global configuration for the Library Management System."""
import os

BASE_DIR = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
DATA_DIR = os.path.join(BASE_DIR, "data")
BACKUP_DIR = os.path.join(DATA_DIR, "backup")
CHART_DIR = os.path.join(DATA_DIR, "charts")
EXPORT_DIR = os.path.join(DATA_DIR, "export")
LOG_DIR = os.path.join(BASE_DIR, "logs")
DB_PATH = os.path.join(DATA_DIR, "library.db")

FILE_PATHS = {
    "base_dir": BASE_DIR,
    "data_dir": DATA_DIR,
    "backup_dir": BACKUP_DIR,
    "chart_dir": CHART_DIR,
    "export_dir": EXPORT_DIR,
    "log_dir": LOG_DIR,
    "operation_log": os.path.join(LOG_DIR, "operation.log"),
    "system_log": os.path.join(LOG_DIR, "system.log"),
    "db_path": DB_PATH,
}

MAX_BORROW_REGULAR = 5
MAX_BORROW_ADMIN = 10
MAX_SAME_BOOK_BORROW = 2
LOAN_PERIOD_DAYS = 30
LOW_STOCK_THRESHOLD = 5
DB_POOL_SIZE = 5
BACKUP_INTERVAL_HOURS = 24
DEFAULT_ADMIN_ID = "admin"
DEFAULT_ADMIN_PASSWORD = "admin123"
MIN_PASSWORD_LENGTH = 6
MAX_PASSWORD_LENGTH = 40


def ensure_directories():
    """Create the data, backup, chart, export and log directories if needed."""
    for key in ("data_dir", "backup_dir", "chart_dir", "export_dir", "log_dir"):
        try:
            os.makedirs(FILE_PATHS[key], exist_ok=True)
        except OSError as exc:
            print(f"Warning: cannot create directory {FILE_PATHS[key]}: {exc}")
