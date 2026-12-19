"""Application-wide configuration constants and directory helpers."""
import os

SRC_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
PROJECT_ROOT = os.path.dirname(SRC_DIR)

DATA_DIR = os.path.join(PROJECT_ROOT, "data")
CHARTS_DIR = os.path.join(DATA_DIR, "charts")
BACKUP_DIR = os.path.join(DATA_DIR, "backup")
EXPORT_DIR = os.path.join(DATA_DIR, "export")
LOG_DIR = os.path.join(PROJECT_ROOT, "logs")
DB_PATH = os.path.join(DATA_DIR, "library.db")

FILE_PATHS = {
    "project_root": PROJECT_ROOT,
    "data_dir": DATA_DIR,
    "charts_dir": CHARTS_DIR,
    "backup_dir": BACKUP_DIR,
    "export_dir": EXPORT_DIR,
    "log_dir": LOG_DIR,
    "db_path": DB_PATH,
}

SYSTEM_VERSION = "1.0.0"
DB_POOL_SIZE = 5

# Circulation rules
BORROW_LIMIT_USER = 5          # regular users: maximum simultaneous loans
BORROW_LIMIT_ADMIN = 10        # administrators: maximum simultaneous loans
MAX_COPIES_PER_USER = 2        # maximum copies of the same book held by one user
LOAN_PERIOD_DAYS = 30          # default loan period

# Inventory rules
LOW_STOCK_THRESHOLD = 5        # books with fewer copies are listed as insufficient stock

# Backup rules
BACKUP_INTERVAL_SECONDS = 24 * 60 * 60

# Default administrator created on first start-up (change the password after first login)
DEFAULT_ADMIN_ID = "admin"
DEFAULT_ADMIN_NAME = "Administrator"
DEFAULT_ADMIN_PASSWORD = "admin123"


def ensure_directories() -> None:
    """Create the data, backup, chart, export and log directories if they are missing."""
    for path in (DATA_DIR, CHARTS_DIR, BACKUP_DIR, EXPORT_DIR, LOG_DIR):
        try:
            os.makedirs(path, exist_ok=True)
        except OSError as exc:
            print(f"Warning: cannot create directory '{path}': {exc}")
