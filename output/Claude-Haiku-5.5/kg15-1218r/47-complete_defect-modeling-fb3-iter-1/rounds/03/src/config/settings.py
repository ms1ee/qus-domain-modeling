"""Application-wide configuration settings."""

import os

BASE_DIR = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
DATA_DIR = os.path.join(BASE_DIR, "data")
LOG_DIR = os.path.join(BASE_DIR, "logs")

FILE_PATHS = {
    "base_dir": BASE_DIR,
    "data_dir": DATA_DIR,
    "db_file": os.path.join(DATA_DIR, "library.db"),
    "backup_dir": os.path.join(DATA_DIR, "backup"),
    "charts_dir": os.path.join(DATA_DIR, "charts"),
    "export_dir": os.path.join(DATA_DIR, "export"),
    "log_dir": LOG_DIR,
}

# Circulation rules
MAX_BORROW_LIMIT = 3
LOAN_PERIOD_DAYS = 30
LOW_STOCK_THRESHOLD = 3

# Maintenance
BACKUP_INTERVAL_SECONDS = 24 * 60 * 60
CHART_RETENTION_DAYS = 30

# Database
DB_POOL_SIZE = 5
DB_TIMEOUT_SECONDS = 10
DB_MODE = "sqlite"


def ensure_directories():
    """Create all output directories. Errors are ignored here and reported by callers."""
    for key in ("data_dir", "backup_dir", "charts_dir", "export_dir", "log_dir"):
        try:
            os.makedirs(FILE_PATHS[key], exist_ok=True)
        except OSError:
            pass
