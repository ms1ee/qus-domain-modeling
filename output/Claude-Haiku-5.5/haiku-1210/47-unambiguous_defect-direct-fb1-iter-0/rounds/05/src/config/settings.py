"""Global configuration for the Library Management System."""

import os

BASE_DIR = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", ".."))
DATA_DIR = os.path.join(BASE_DIR, "data")
LOG_DIR = os.path.join(BASE_DIR, "logs")

FILE_PATHS = {
    "base_dir": BASE_DIR,
    "data_dir": DATA_DIR,
    "database_file": os.path.join(DATA_DIR, "library.db"),
    "charts_dir": os.path.join(DATA_DIR, "charts"),
    "backup_dir": os.path.join(DATA_DIR, "backup"),
    "export_dir": os.path.join(DATA_DIR, "exports"),
    "log_dir": LOG_DIR,
    "log_file": os.path.join(LOG_DIR, "system.log"),
}

APP_NAME = "Library Management System"
APP_VERSION = "1.0.0"

DB_TIMEOUT_SECONDS = 10
DB_POOL_SIZE = 5

LOAN_PERIOD_DAYS = 30
BORROW_LIMIT_USER = 5
BORROW_LIMIT_ADMIN = 10
LOW_STOCK_THRESHOLD = 3

STUDENT_ID_MIN_LENGTH = 4
STUDENT_ID_MAX_LENGTH = 12
PASSWORD_MIN_LENGTH = 6
PASSWORD_MAX_LENGTH = 20
NAME_MAX_LENGTH = 20
CONTACT_MAX_LENGTH = 30
BOOK_ID_MAX_LENGTH = 30
BOOK_NAME_MAX_LENGTH = 30
AUTHOR_MAX_LENGTH = 20
CATEGORY_MAX_LENGTH = 10
PUBLISHER_MAX_LENGTH = 30
SEARCH_TERM_MAX_LENGTH = 50
MAX_STOCK = 1000000

AUTO_BACKUP_INTERVAL_SECONDS = 24 * 60 * 60
CHART_RETENTION_DAYS = 7

# Default administrator created on first initialization. Change the password after first login.
DEFAULT_ADMIN_ID = "admin"
DEFAULT_ADMIN_NAME = "Administrator"
DEFAULT_ADMIN_PASSWORD = "Admin123"


def ensure_directories():
    """Create the output directories used by the program. Returns True if all exist."""
    all_ok = True
    for key in ("data_dir", "charts_dir", "backup_dir", "export_dir", "log_dir"):
        try:
            os.makedirs(FILE_PATHS[key], exist_ok=True)
        except OSError:
            all_ok = False
    return all_ok
