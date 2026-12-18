"""Global configuration settings for the Library Management System."""
import os

SRC_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
BASE_DIR = os.path.dirname(SRC_DIR)
DATA_DIR = os.path.join(BASE_DIR, "data")
LOG_DIR = os.path.join(BASE_DIR, "logs")

FILE_PATHS = {
    "base_dir": BASE_DIR,
    "data_dir": DATA_DIR,
    "database": os.path.join(DATA_DIR, "library.db"),
    "charts_dir": os.path.join(DATA_DIR, "charts"),
    "backup_dir": os.path.join(DATA_DIR, "backup"),
    "export_dir": os.path.join(DATA_DIR, "export"),
    "log_dir": LOG_DIR,
    "log_file": os.path.join(LOG_DIR, "system.log"),
}

# Circulation rules
MAX_BORROW_LIMIT = 10                # maximum simultaneous loans per user
LOAN_PERIOD_DAYS = 30                # default loan period (configurable)
MAX_RESERVATIONS_PER_BOOK = 10       # size limit of a reservation queue
LOW_STOCK_THRESHOLD = 3              # books with stock below this are reported

# Backup and database settings
BACKUP_INTERVAL_SECONDS = 24 * 60 * 60   # automatic backup every day
DB_POOL_SIZE = 5
DB_TIMEOUT_SECONDS = 10

# Default administrator created on the first run (change its password after first login)
DEFAULT_ADMIN_ID = "admin"
DEFAULT_ADMIN_NAME = "Administrator"
DEFAULT_ADMIN_PASSWORD = "admin123"


def ensure_directories():
    """Create the output directories used by the system if they do not exist."""
    for key in ("data_dir", "charts_dir", "backup_dir", "export_dir", "log_dir"):
        try:
            os.makedirs(FILE_PATHS[key], exist_ok=True)
        except OSError as exc:
            print(f"Warning: cannot create directory {FILE_PATHS[key]}: {exc}")


ensure_directories()
