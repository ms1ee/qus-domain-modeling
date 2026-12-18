"""Global configuration settings for the Library Management System."""
import os

BASE_DIR = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
DATA_DIR = os.path.join(BASE_DIR, "data")
LOG_DIR = os.path.join(BASE_DIR, "logs")

FILE_PATHS = {
    "base_dir": BASE_DIR,
    "data_dir": DATA_DIR,
    "db_file": os.path.join(DATA_DIR, "library.db"),
    "charts_dir": os.path.join(DATA_DIR, "charts"),
    "backup_dir": os.path.join(DATA_DIR, "backup"),
    "export_dir": os.path.join(DATA_DIR, "export"),
    "log_dir": LOG_DIR,
    "log_file": os.path.join(LOG_DIR, "system.log"),
}

DB_POOL_SIZE = 5
DB_TIMEOUT_SECONDS = 10

MAX_BORROW_USER = 5
MAX_BORROW_ADMIN = 10
LOAN_PERIOD_DAYS = 30
LOW_STOCK_THRESHOLD = 3
BACKUP_INTERVAL_HOURS = 24

DEFAULT_ADMIN_ID = "admin"
DEFAULT_ADMIN_PASSWORD = "admin123"
DEFAULT_ADMIN_NAME = "Administrator"

PASSWORD_MIN_LENGTH = 6
PASSWORD_MAX_LENGTH = 20
STUDENT_ID_MIN_LENGTH = 4
STUDENT_ID_MAX_LENGTH = 20  # matches the StudentId VARCHAR(20) column in the user table

DATE_FORMAT = "%Y-%m-%d"
CANCEL_KEYWORD = "!"


def ensure_directories():
    """Create the output directories used by the system (may raise OSError)."""
    for key in ("data_dir", "charts_dir", "backup_dir", "export_dir", "log_dir"):
        os.makedirs(FILE_PATHS[key], exist_ok=True)
