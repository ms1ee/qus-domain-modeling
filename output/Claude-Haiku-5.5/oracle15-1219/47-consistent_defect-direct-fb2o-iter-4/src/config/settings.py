"""Global configuration settings for the Library Management System."""
import os

SRC_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
BASE_DIR = os.path.dirname(SRC_DIR)
DATA_DIR = os.path.join(BASE_DIR, "data")
LOG_DIR = os.path.join(BASE_DIR, "logs")

FILE_PATHS = {
    "base_dir": BASE_DIR,
    "data_dir": DATA_DIR,
    "log_dir": LOG_DIR,
    "charts_dir": os.path.join(DATA_DIR, "charts"),
    "backup_dir": os.path.join(DATA_DIR, "backup"),
    "export_dir": os.path.join(DATA_DIR, "export"),
    "database_file": os.path.join(DATA_DIR, "library.db"),
}

DB_PATH = FILE_PATHS["database_file"]
DB_TIMEOUT_SECONDS = 10
POOL_SIZE = 5

OPERATION_LOG_FILE = os.path.join(LOG_DIR, "operation.log")
SYSTEM_LOG_FILE = os.path.join(LOG_DIR, "system.log")

MAX_BORROW_REGULAR = 5
MAX_BORROW_ADMIN = 10
# A user may not hold the same book twice (section 4.1.2 of the PRD).
MAX_COPIES_PER_USER_PER_BOOK = 1
LOAN_PERIOD_DAYS = 30
LOW_STOCK_THRESHOLD = 5
BACKUP_INTERVAL_HOURS = 24

DATE_FORMAT = "%Y-%m-%d"
APP_NAME = "Library Management System"


def ensure_directories():
    """Create all output directories used by the program."""
    for key in ("data_dir", "log_dir", "charts_dir", "backup_dir", "export_dir"):
        os.makedirs(FILE_PATHS[key], exist_ok=True)
