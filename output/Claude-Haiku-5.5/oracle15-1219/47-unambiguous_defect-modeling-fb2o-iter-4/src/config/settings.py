"""Global configuration settings for the library management system."""
import os

ROOT_DIR = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
DATA_DIR = os.path.join(ROOT_DIR, "data")
LOG_DIR = os.path.join(ROOT_DIR, "logs")

FILE_PATHS = {
    "root_dir": ROOT_DIR,
    "data_dir": DATA_DIR,
    "db_file": os.path.join(DATA_DIR, "library.db"),
    "charts_dir": os.path.join(DATA_DIR, "charts"),
    "backup_dir": os.path.join(DATA_DIR, "backup"),
    "export_dir": os.path.join(DATA_DIR, "exports"),
    "log_dir": LOG_DIR,
    "log_file": os.path.join(LOG_DIR, "system.log"),
}

APP_NAME = "Library Management System"
APP_VERSION = "1.0.0"

# Circulation rules
BORROW_LIMITS = {"user": 3, "admin": 10}
LOAN_PERIOD_DAYS = 30
LOW_STOCK_THRESHOLD = 3

# Validation rules
STUDENT_ID_MIN_LENGTH = 4
STUDENT_ID_MAX_LENGTH = 10
PASSWORD_MIN_LENGTH = 6
PASSWORD_MAX_LENGTH = 20

# Database / backup settings
DB_CONNECTION_POOL_SIZE = 5
DB_BUSY_TIMEOUT_SECONDS = 10
BACKUP_INTERVAL_SECONDS = 24 * 60 * 60

# Default administrator created on first start (change the password after first login)
DEFAULT_ADMIN_ID = "admin"
DEFAULT_ADMIN_PASSWORD = "admin123"


def ensure_directories():
    """Create the output directories (data, charts, backup, exports, logs). Returns True on success."""
    success = True
    for key in ("data_dir", "charts_dir", "backup_dir", "export_dir", "log_dir"):
        try:
            os.makedirs(FILE_PATHS[key], exist_ok=True)
        except OSError as exc:
            success = False
            print(f"Warning: cannot create directory {FILE_PATHS[key]}: {exc}")
    return success
