"""Central configuration for the Library Management System."""
import os

SRC_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
PROJECT_ROOT = os.path.dirname(SRC_DIR)

DATA_DIR = os.path.join(PROJECT_ROOT, "data")
LOG_DIR = os.path.join(PROJECT_ROOT, "logs")
CHART_DIR = os.path.join(DATA_DIR, "charts")
BACKUP_DIR = os.path.join(DATA_DIR, "backup")
EXPORT_DIR = os.path.join(DATA_DIR, "export")
DB_FILE = os.path.join(DATA_DIR, "library.db")

FILE_PATHS = {
    "root_dir": PROJECT_ROOT,
    "data_dir": DATA_DIR,
    "log_dir": LOG_DIR,
    "chart_dir": CHART_DIR,
    "backup_dir": BACKUP_DIR,
    "export_dir": EXPORT_DIR,
    "db_file": DB_FILE,
    "operation_log": os.path.join(LOG_DIR, "operation.log"),
    "system_log": os.path.join(LOG_DIR, "system.log"),
}

DB_POOL_SIZE = 5
DB_TIMEOUT_SECONDS = 10

MAX_BORROW_REGULAR = 5
MAX_BORROW_ADMIN = 10
MAX_SAME_BOOK_BORROW = 2
LOAN_DAYS = 30
LOW_STOCK_THRESHOLD = 5
BACKUP_INTERVAL_HOURS = 24

DEFAULT_ADMIN_ID = "admin"
DEFAULT_ADMIN_PASSWORD = "admin123"
DEFAULT_ADMIN_NAME = "Administrator"

APP_VERSION = "1.0.0"


def ensure_directories():
    """Create the output directories used by the program if they do not exist."""
    for key in ("data_dir", "log_dir", "chart_dir", "backup_dir", "export_dir"):
        os.makedirs(FILE_PATHS[key], exist_ok=True)
