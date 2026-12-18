"""Global configuration settings for the Library Management System."""

import os

PROJECT_ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
DATA_DIR = os.path.join(PROJECT_ROOT, "data")
LOG_DIR = os.path.join(PROJECT_ROOT, "logs")

FILE_PATHS = {
    "project_root": PROJECT_ROOT,
    "data_dir": DATA_DIR,
    "db_file": os.path.join(DATA_DIR, "library.db"),
    "backup_dir": os.path.join(DATA_DIR, "backup"),
    "chart_dir": os.path.join(DATA_DIR, "charts"),
    "export_dir": os.path.join(DATA_DIR, "export"),
    "log_dir": LOG_DIR,
    "operation_log": os.path.join(LOG_DIR, "operation.log"),
    "system_log": os.path.join(LOG_DIR, "system.log"),
}

# Circulation rules
LOAN_PERIOD_DAYS = 30
MAX_BORROW_REGULAR = 5
MAX_BORROW_ADMIN = 10
MAX_COPIES_PER_USER_PER_BOOK = 2
LOW_STOCK_THRESHOLD = 5

# Backup and database settings
BACKUP_INTERVAL_HOURS = 24
DB_POOL_SIZE = 5

# Default administrator created on first initialisation (change the password after first login)
DEFAULT_ADMIN_ID = "admin"
DEFAULT_ADMIN_PASSWORD = "admin123"
DEFAULT_ADMIN_NAME = "Administrator"


def ensure_directories():
    """Create the output directories used by the system if they do not exist."""
    for key in ("data_dir", "backup_dir", "chart_dir", "export_dir", "log_dir"):
        try:
            os.makedirs(FILE_PATHS[key], exist_ok=True)
        except OSError:
            pass
