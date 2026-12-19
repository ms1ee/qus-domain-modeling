"""Application-wide configuration constants and output directory setup."""
import os

SRC_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
PROJECT_ROOT = os.path.dirname(SRC_DIR)

DATA_DIR = os.path.join(PROJECT_ROOT, "data")
CHARTS_DIR = os.path.join(DATA_DIR, "charts")
BACKUP_DIR = os.path.join(DATA_DIR, "backup")
EXPORT_DIR = os.path.join(DATA_DIR, "export")
LOG_DIR = os.path.join(PROJECT_ROOT, "logs")
LOG_FILE = os.path.join(LOG_DIR, "system.log")
DB_PATH = os.path.join(DATA_DIR, "library.db")

FILE_PATHS = {
    "log_dir": LOG_DIR,
    "log_file": LOG_FILE,
    "data_dir": DATA_DIR,
    "charts_dir": CHARTS_DIR,
    "backup_dir": BACKUP_DIR,
    "export_dir": EXPORT_DIR,
    "db_path": DB_PATH,
}

# Maximum number of books that can be on loan at the same time.
# Administrators are allowed more books than regular users.
BORROW_LIMITS = {"user": 3, "admin": 10}
LOAN_PERIOD_DAYS = 30
LOW_STOCK_THRESHOLD = 3
CONNECTION_POOL_SIZE = 5
AUTO_BACKUP_INTERVAL_HOURS = 24
CHART_RETENTION_DAYS = 7

DEFAULT_ADMIN_ID = "admin"
DEFAULT_ADMIN_NAME = "Administrator"
DEFAULT_ADMIN_PASSWORD = "admin123"


def ensure_directories():
    """Create output directories (data, charts, backup, export, logs)."""
    for path in (DATA_DIR, CHARTS_DIR, BACKUP_DIR, EXPORT_DIR, LOG_DIR):
        try:
            os.makedirs(path, exist_ok=True)
        except OSError:
            pass


ensure_directories()
