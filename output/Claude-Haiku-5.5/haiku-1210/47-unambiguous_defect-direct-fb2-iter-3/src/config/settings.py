"""Application configuration: filesystem layout, database options and business rules."""
import os

SRC_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
PROJECT_ROOT = os.path.dirname(SRC_DIR)
DATA_DIR = os.path.join(PROJECT_ROOT, "data")

FILE_PATHS = {
    "project_root": PROJECT_ROOT,
    "data_dir": DATA_DIR,
    "db_file": os.path.join(DATA_DIR, "library.db"),
    "backup_dir": os.path.join(DATA_DIR, "backup"),
    "charts_dir": os.path.join(DATA_DIR, "charts"),
    "export_dir": os.path.join(DATA_DIR, "export"),
    "log_dir": os.path.join(PROJECT_ROOT, "logs"),
}

DB_POOL_SIZE = 5
DB_TIMEOUT_SECONDS = 10

LOAN_PERIOD_DAYS = 30
BORROW_LIMIT_USER = 5
BORROW_LIMIT_ADMIN = 10
LOW_STOCK_THRESHOLD = 3
MAX_STOCK_QUANTITY = 1000000

BACKUP_INTERVAL_SECONDS = 24 * 60 * 60
CHART_RETENTION_DAYS = 30

STUDENT_ID_MIN_LENGTH = 4
STUDENT_ID_MAX_LENGTH = 10
MIN_PASSWORD_LENGTH = 6
MAX_PASSWORD_LENGTH = 20

DEFAULT_ADMIN_ID = "admin"
DEFAULT_ADMIN_PASSWORD = "admin123"


def ensure_directories():
    """Create the output directories (data, backup, charts, export, logs) if missing."""
    for key in ("data_dir", "backup_dir", "charts_dir", "export_dir", "log_dir"):
        try:
            os.makedirs(FILE_PATHS[key], exist_ok=True)
        except OSError:
            pass
