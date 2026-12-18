"""Application-wide configuration constants and directory setup."""
import os

BASE_DIR = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
DATA_DIR = os.path.join(BASE_DIR, "data")
CHARTS_DIR = os.path.join(DATA_DIR, "charts")
BACKUP_DIR = os.path.join(DATA_DIR, "backup")
EXPORT_DIR = os.path.join(DATA_DIR, "export")
LOG_DIR = os.path.join(BASE_DIR, "logs")
DB_FILE = os.path.join(DATA_DIR, "library.db")
LOG_FILE = os.path.join(LOG_DIR, "system.log")

FILE_PATHS = {
    "base_dir": BASE_DIR,
    "data_dir": DATA_DIR,
    "charts_dir": CHARTS_DIR,
    "backup_dir": BACKUP_DIR,
    "export_dir": EXPORT_DIR,
    "log_dir": LOG_DIR,
    "log_file": LOG_FILE,
    "db_file": DB_FILE,
}

APP_VERSION = "1.0.0"
DB_TIMEOUT_SECONDS = 10
POOL_SIZE = 5
BORROW_LIMITS = {"user": 5, "admin": 10}
LOAN_PERIOD_DAYS = 30
LOW_STOCK_THRESHOLD = 3
AUTO_BACKUP_INTERVAL_HOURS = 24
CHART_RETENTION_DAYS = 7
DEFAULT_ADMIN_ID = "admin"
DEFAULT_ADMIN_PASSWORD = "admin123"
DEFAULT_ADMIN_NAME = "Administrator"


def ensure_directories():
    """Create the output directories used by the system (failures are reported, not fatal)."""
    for key in ("data_dir", "charts_dir", "backup_dir", "export_dir", "log_dir"):
        try:
            os.makedirs(FILE_PATHS[key], exist_ok=True)
        except OSError as exc:
            print(f"Warning: could not create directory {FILE_PATHS[key]}: {exc}")
