"""Global configuration settings for the library management system."""
import os

ROOT_DIR = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
DATA_DIR = os.path.join(ROOT_DIR, "data")

FILE_PATHS = {
    "root_dir": ROOT_DIR,
    "data_dir": DATA_DIR,
    "log_dir": os.path.join(ROOT_DIR, "logs"),
    "log_file": os.path.join(ROOT_DIR, "logs", "system.log"),
    "chart_dir": os.path.join(DATA_DIR, "charts"),
    "backup_dir": os.path.join(DATA_DIR, "backup"),
    "export_dir": os.path.join(DATA_DIR, "export"),
}

DB_PATH = os.path.join(DATA_DIR, "library.db")
DB_POOL_SIZE = 5
DB_TIMEOUT_SECONDS = 10

# Maximum number of books a regular user may hold on loan at the same time.
MAX_BORROW_LIMIT = 10
LOAN_PERIOD_DAYS = 30
LOW_STOCK_THRESHOLD = 3
MAX_RESERVATION_QUEUE = 5
BACKUP_INTERVAL_SECONDS = 24 * 60 * 60
CHART_RETENTION_DAYS = 7
PASSWORD_MIN_LENGTH = 6
PASSWORD_MAX_LENGTH = 64

DEFAULT_ADMIN_ID = "admin"
DEFAULT_ADMIN_PASSWORD = "admin123"
DEFAULT_ADMIN_NAME = "Administrator"


def ensure_directories():
    """Create all output directories. Returns True if every directory is available."""
    ok = True
    for key in ("data_dir", "log_dir", "chart_dir", "backup_dir", "export_dir"):
        try:
            os.makedirs(FILE_PATHS[key], exist_ok=True)
        except OSError:
            ok = False
    return ok
