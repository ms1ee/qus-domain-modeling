"""Application-wide configuration constants and directory helpers."""
import os

PROJECT_ROOT = os.path.abspath(
    os.path.join(os.path.dirname(os.path.abspath(__file__)), os.pardir, os.pardir)
)
DATA_DIR = os.path.join(PROJECT_ROOT, "data")

FILE_PATHS = {
    "project_root": PROJECT_ROOT,
    "data_dir": DATA_DIR,
    "db_file": os.path.join(DATA_DIR, "library.db"),
    "backup_dir": os.path.join(DATA_DIR, "backup"),
    "chart_dir": os.path.join(DATA_DIR, "charts"),
    "export_dir": os.path.join(DATA_DIR, "export"),
    "log_dir": os.path.join(PROJECT_ROOT, "logs"),
}

LOG_FILE_NAME = "system.log"

DB_POOL_SIZE = 5
DB_TIMEOUT_SECONDS = 10.0

LOAN_PERIOD_DAYS = 30
USER_BORROW_LIMIT = 5
ADMIN_BORROW_LIMIT = 10
LOW_STOCK_THRESHOLD = 3

BACKUP_INTERVAL_SECONDS = 24 * 60 * 60
BACKUP_CHECK_INTERVAL_SECONDS = 60
CHART_RETENTION_DAYS = 30

DEFAULT_ADMIN_ID = "admin"
DEFAULT_ADMIN_NAME = "Administrator"
DEFAULT_ADMIN_PASSWORD = "admin123"


def ensure_directories():
    """Create all output directories if they do not exist yet."""
    for key in ("data_dir", "backup_dir", "chart_dir", "export_dir", "log_dir"):
        try:
            os.makedirs(FILE_PATHS[key], exist_ok=True)
        except OSError as exc:
            print(f"Warning: could not create directory {FILE_PATHS[key]}: {exc}")
