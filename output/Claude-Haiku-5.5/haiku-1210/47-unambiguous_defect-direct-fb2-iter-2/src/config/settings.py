"""Application-wide configuration: paths, database options and business rules."""
import os

SRC_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
ROOT_DIR = os.path.dirname(SRC_DIR)
DATA_DIR = os.path.join(ROOT_DIR, "data")
LOG_DIR = os.path.join(ROOT_DIR, "logs")

FILE_PATHS = {
    "root_dir": ROOT_DIR,
    "data_dir": DATA_DIR,
    "charts_dir": os.path.join(DATA_DIR, "charts"),
    "backup_dir": os.path.join(DATA_DIR, "backup"),
    "export_dir": os.path.join(DATA_DIR, "export"),
    "log_dir": LOG_DIR,
    "log_file": os.path.join(LOG_DIR, "system.log"),
    "db_file": os.path.join(DATA_DIR, "library.db"),
}

DATABASE = {
    "mode": "sqlite",
    "timeout": 10.0,
    "pool_size": 5,
}

# Borrowing limits: administrators may hold more books than regular users.
BORROW_LIMITS = {"user": 5, "admin": 10}
LOAN_PERIOD_DAYS = 30
LOW_STOCK_THRESHOLD = 3
BACKUP_INTERVAL_HOURS = 24
BACKUP_KEEP_COUNT = 10
CHART_KEEP_COUNT = 20

PASSWORD_MIN_LENGTH = 6
PASSWORD_MAX_LENGTH = 20

DEFAULT_ADMIN_ID = "admin"
DEFAULT_ADMIN_NAME = "Administrator"
DEFAULT_ADMIN_PASSWORD = "admin123"


def ensure_directories():
    """Create the output directories (data, charts, backup, export, logs)."""
    ok = True
    for key in ("data_dir", "charts_dir", "backup_dir", "export_dir", "log_dir"):
        try:
            os.makedirs(FILE_PATHS[key], exist_ok=True)
        except OSError:
            ok = False
    return ok
