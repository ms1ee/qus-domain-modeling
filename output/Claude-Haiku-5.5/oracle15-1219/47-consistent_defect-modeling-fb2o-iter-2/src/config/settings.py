"""Global configuration for the Library Management System."""
import os

SRC_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
PROJECT_ROOT = os.path.dirname(SRC_DIR)

DATA_DIR = os.path.join(PROJECT_ROOT, "data")
BACKUP_DIR = os.path.join(DATA_DIR, "backup")
CHARTS_DIR = os.path.join(DATA_DIR, "charts")
EXPORT_DIR = os.path.join(DATA_DIR, "export")
LOG_DIR = os.path.join(PROJECT_ROOT, "logs")
DB_FILE = os.path.join(DATA_DIR, "library.db")

FILE_PATHS = {
    "log_dir": LOG_DIR,
    "data_dir": DATA_DIR,
    "backup_dir": BACKUP_DIR,
    "charts_dir": CHARTS_DIR,
    "export_dir": EXPORT_DIR,
    "db_file": DB_FILE,
    "operation_log": os.path.join(LOG_DIR, "operation.log"),
    "system_log": os.path.join(LOG_DIR, "system.log"),
}

APP_NAME = "Library Management System"
APP_VERSION = "1.0.0"

# Circulation rules (Section 3.3.1 and 4.1.2 of the PRD)
MAX_BORROW_USER = 5
MAX_BORROW_ADMIN = 10
# The same user may not borrow the same book twice (Section 4.1.2).
DUPLICATE_BORROW_LIMIT = 1
LOAN_PERIOD_DAYS = 30

# Inventory warning threshold used by system statistics
LOW_STOCK_THRESHOLD = 5

BACKUP_INTERVAL_HOURS = 24
DB_POOL_SIZE = 5

DEFAULT_ADMIN_ID = "admin"
DEFAULT_ADMIN_PASSWORD = "admin123"

CANCEL_TOKEN = "!cancel"
