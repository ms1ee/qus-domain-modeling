"""Global configuration settings and file locations."""
import os

PROJECT_ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
DATA_DIR = os.path.join(PROJECT_ROOT, "data")
LOG_DIR = os.path.join(PROJECT_ROOT, "logs")
CHART_DIR = os.path.join(DATA_DIR, "charts")
BACKUP_DIR = os.path.join(DATA_DIR, "backup")
EXPORT_DIR = os.path.join(DATA_DIR, "export")
SQLITE_DB_PATH = os.path.join(DATA_DIR, "library.db")
LOG_FILE = os.path.join(LOG_DIR, "system.log")

FILE_PATHS = {
    "data_dir": DATA_DIR,
    "log_dir": LOG_DIR,
    "log_file": LOG_FILE,
    "chart_dir": CHART_DIR,
    "backup_dir": BACKUP_DIR,
    "export_dir": EXPORT_DIR,
    "db_file": SQLITE_DB_PATH,
}

BORROW_LIMIT_USER = 5
BORROW_LIMIT_ADMIN = 10
LOAN_PERIOD_DAYS = 30
LOW_STOCK_THRESHOLD = 3
BACKUP_INTERVAL_SECONDS = 24 * 60 * 60
CHART_RETENTION_DAYS = 7
POOL_SIZE = 5

# Initial administrator account created on first startup if no administrator exists.
# Change the password after the first login.
DEFAULT_ADMIN_ID = "admin"
DEFAULT_ADMIN_NAME = "Administrator"
DEFAULT_ADMIN_PASSWORD = "admin123"


def ensure_directories():
    """Create all output directories. Returns a list of error descriptions (empty when OK)."""
    errors = []
    for directory in (DATA_DIR, LOG_DIR, CHART_DIR, BACKUP_DIR, EXPORT_DIR):
        try:
            os.makedirs(directory, exist_ok=True)
        except OSError as exc:
            errors.append(f"{directory}: {exc}")
    return errors
