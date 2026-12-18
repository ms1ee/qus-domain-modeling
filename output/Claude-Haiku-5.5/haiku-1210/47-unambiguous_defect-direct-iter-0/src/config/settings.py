"""Application-wide settings and file locations.

The project root is the parent directory of the src/ folder. All runtime
artifacts (database, charts, backups, exports, logs) live under the root.
"""
import os

SRC_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
PROJECT_ROOT = os.path.dirname(SRC_DIR)
DATA_DIR = os.path.join(PROJECT_ROOT, "data")
LOG_DIR = os.path.join(PROJECT_ROOT, "logs")

FILE_PATHS = {
    "project_root": PROJECT_ROOT,
    "data_dir": DATA_DIR,
    "chart_dir": os.path.join(DATA_DIR, "charts"),
    "backup_dir": os.path.join(DATA_DIR, "backup"),
    "export_dir": os.path.join(DATA_DIR, "export"),
    "db_file": os.path.join(DATA_DIR, "library.db"),
    "log_dir": LOG_DIR,
    "log_file": os.path.join(LOG_DIR, "system.log"),
}

# Circulation rules
BORROW_LIMITS = {"user": 5, "admin": 10}
LOAN_PERIOD_DAYS = 30
LOW_STOCK_THRESHOLD = 3

# Backups
BACKUP_INTERVAL_SECONDS = 24 * 60 * 60

# Database
DB_POOL_SIZE = 5

# Validation rules
PASSWORD_MIN_LENGTH = 6
PASSWORD_MAX_LENGTH = 32
DATE_FORMAT = "%Y-%m-%d"

# Bootstrap administrator created when no administrator exists
DEFAULT_ADMIN_ID = "admin001"
DEFAULT_ADMIN_PASSWORD = "admin123"
DEFAULT_ADMIN_NAME = "Administrator"

_REQUIRED_DIR_KEYS = ("data_dir", "chart_dir", "backup_dir", "export_dir", "log_dir")


def ensure_directories():
    """Create all output directories. Returns False if any could not be created."""
    all_ok = True
    for key in _REQUIRED_DIR_KEYS:
        try:
            os.makedirs(FILE_PATHS[key], exist_ok=True)
        except OSError:
            all_ok = False
    return all_ok
