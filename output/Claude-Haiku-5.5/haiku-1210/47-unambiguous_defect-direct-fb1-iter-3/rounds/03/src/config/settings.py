"""Application-wide configuration settings."""
import os

SRC_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
PROJECT_ROOT = os.path.dirname(SRC_DIR)
DATA_DIR = os.path.join(PROJECT_ROOT, "data")
LOG_DIR = os.path.join(PROJECT_ROOT, "logs")

FILE_PATHS = {
    "project_root": PROJECT_ROOT,
    "data_dir": DATA_DIR,
    "db_file": os.path.join(DATA_DIR, "library.db"),
    "charts_dir": os.path.join(DATA_DIR, "charts"),
    "backup_dir": os.path.join(DATA_DIR, "backup"),
    "export_dir": os.path.join(DATA_DIR, "export"),
    "log_dir": LOG_DIR,
    "log_file": os.path.join(LOG_DIR, "system.log"),
}

LOAN_PERIOD_DAYS = 30
MAX_BORROW_REGULAR = 5
MAX_BORROW_ADMIN = 10
LOW_STOCK_THRESHOLD = 3
BACKUP_INTERVAL_HOURS = 24
CHART_RETENTION_DAYS = 30
DB_POOL_SIZE = 5
DB_TIMEOUT_SECONDS = 10
STUDENT_ID_MIN_LENGTH = 4
STUDENT_ID_MAX_LENGTH = 20
PASSWORD_MIN_LENGTH = 6
PASSWORD_MAX_LENGTH = 20


def ensure_directories():
    """Create the output directories used by the system."""
    for key in ("data_dir", "charts_dir", "backup_dir", "export_dir", "log_dir"):
        try:
            os.makedirs(FILE_PATHS[key], exist_ok=True)
        except OSError:
            pass


ensure_directories()
