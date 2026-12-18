"""Global configuration settings for the Library Management System."""
import os

SRC_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
PROJECT_ROOT = os.path.dirname(SRC_DIR)

DATA_DIR = os.path.join(PROJECT_ROOT, "data")
CHART_DIR = os.path.join(DATA_DIR, "charts")
BACKUP_DIR = os.path.join(DATA_DIR, "backup")
EXPORT_DIR = os.path.join(DATA_DIR, "export")
LOG_DIR = os.path.join(PROJECT_ROOT, "logs")
DB_FILE = os.path.join(DATA_DIR, "library.db")

FILE_PATHS = {
    "project_root": PROJECT_ROOT,
    "data_dir": DATA_DIR,
    "chart_dir": CHART_DIR,
    "backup_dir": BACKUP_DIR,
    "export_dir": EXPORT_DIR,
    "log_dir": LOG_DIR,
    "db_file": DB_FILE,
}

# Circulation rules
BORROW_LIMIT_USER = 5
BORROW_LIMIT_ADMIN = 10
LOAN_PERIOD_DAYS = 30
LOW_STOCK_THRESHOLD = 3

# Maintenance
BACKUP_INTERVAL_SECONDS = 24 * 60 * 60
CHART_RETENTION_DAYS = 7

# Account rules
PASSWORD_MIN_LENGTH = 6
PASSWORD_MAX_LENGTH = 32
DEFAULT_ADMIN_ID = "admin"
DEFAULT_ADMIN_PASSWORD = "admin123"
DEFAULT_ADMIN_NAME = "Administrator"


def ensure_directories():
    """Create all output directories used by the system (silently ignores failures)."""
    for key in ("data_dir", "chart_dir", "backup_dir", "export_dir", "log_dir"):
        try:
            os.makedirs(FILE_PATHS[key], exist_ok=True)
        except OSError:
            pass
