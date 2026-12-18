"""Global configuration for the Library Management System."""
import os

APP_NAME = "Library Management System"
APP_VERSION = "1.0.0"

SRC_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
PROJECT_ROOT = os.path.dirname(SRC_DIR)
DATA_DIR = os.path.join(PROJECT_ROOT, "data")

FILE_PATHS = {
    "project_root": PROJECT_ROOT,
    "data_dir": DATA_DIR,
    "db_file": os.path.join(DATA_DIR, "library.db"),
    "log_dir": os.path.join(PROJECT_ROOT, "logs"),
    "charts_dir": os.path.join(DATA_DIR, "charts"),
    "backup_dir": os.path.join(DATA_DIR, "backup"),
    "export_dir": os.path.join(DATA_DIR, "export"),
}

# Circulation rules
MAX_BORROW_LIMIT = 3
LOAN_PERIOD_DAYS = 30
LOW_STOCK_THRESHOLD = 3

# Backup and database settings
BACKUP_INTERVAL_HOURS = 24
DB_CONNECTION_TIMEOUT = 10


def ensure_directories():
    """Create the output directories if they do not exist."""
    for key in ("data_dir", "log_dir", "charts_dir", "backup_dir", "export_dir"):
        try:
            os.makedirs(FILE_PATHS[key], exist_ok=True)
        except OSError:
            pass


ensure_directories()
