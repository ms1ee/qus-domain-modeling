"""Central configuration: paths, business rules and database settings."""
import os

SRC_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
PROJECT_ROOT = os.path.dirname(SRC_DIR)

DATA_DIR = os.path.join(PROJECT_ROOT, "data")
LOG_DIR = os.path.join(PROJECT_ROOT, "logs")
CHARTS_DIR = os.path.join(DATA_DIR, "charts")
BACKUP_DIR = os.path.join(DATA_DIR, "backup")
EXPORT_DIR = os.path.join(DATA_DIR, "export")
SQLITE_DB_PATH = os.path.join(DATA_DIR, "library.db")

FILE_PATHS = {
    "project_root": PROJECT_ROOT,
    "data_dir": DATA_DIR,
    "log_dir": LOG_DIR,
    "log_file": os.path.join(LOG_DIR, "system.log"),
    "charts_dir": CHARTS_DIR,
    "backup_dir": BACKUP_DIR,
    "export_dir": EXPORT_DIR,
    "sqlite_db": SQLITE_DB_PATH,
}

APP_NAME = "Library Management System"
APP_VERSION = "1.0.0"

# Maximum number of books that can be on loan at the same time, keyed by IsAdmin flag.
BORROW_LIMITS = {0: 5, 1: 10}
LOAN_PERIOD_DAYS = 30
LOW_STOCK_THRESHOLD = 3
BACKUP_INTERVAL_HOURS = 24
DB_POOL_SIZE = 5

DEFAULT_ADMIN_ID = "admin"
DEFAULT_ADMIN_NAME = "Administrator"
DEFAULT_ADMIN_PASSWORD = "admin123"


def ensure_directories():
    """Create all output directories used by the system."""
    for key in ("data_dir", "log_dir", "charts_dir", "backup_dir", "export_dir"):
        os.makedirs(FILE_PATHS[key], exist_ok=True)
