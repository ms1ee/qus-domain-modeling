"""Global configuration settings for the library management system."""

import os

SRC_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
PROJECT_ROOT = os.path.dirname(SRC_DIR)
DATA_DIR = os.path.join(PROJECT_ROOT, "data")
LOG_DIR = os.path.join(PROJECT_ROOT, "logs")

FILE_PATHS = {
    "project_root": PROJECT_ROOT,
    "data_dir": DATA_DIR,
    "database": os.path.join(DATA_DIR, "library.db"),
    "backup_dir": os.path.join(DATA_DIR, "backup"),
    "charts_dir": os.path.join(DATA_DIR, "charts"),
    "export_dir": os.path.join(DATA_DIR, "export"),
    "log_dir": LOG_DIR,
    "log_file": os.path.join(LOG_DIR, "system.log"),
}

MAX_BORROW_LIMIT = 10                     # maximum active loans per user
LOAN_PERIOD_DAYS = 30                     # default loan period
LOW_STOCK_THRESHOLD = 3                   # books with stock below this are "insufficient"
DB_POOL_SIZE = 5                          # connections kept in the pool
DB_BUSY_TIMEOUT_SECONDS = 10              # wait time when the database is locked
BACKUP_INTERVAL_SECONDS = 24 * 60 * 60    # automatic backup interval (daily)
CHART_RETENTION_DAYS = 7                  # charts older than this are cleaned up


def ensure_directories():
    """Create the data, backup, chart, export and log directories if missing."""
    for key in ("data_dir", "backup_dir", "charts_dir", "export_dir", "log_dir"):
        try:
            os.makedirs(FILE_PATHS[key], exist_ok=True)
        except OSError as exc:
            print(f"Warning: could not create directory {FILE_PATHS[key]}: {exc.strerror or exc}")
