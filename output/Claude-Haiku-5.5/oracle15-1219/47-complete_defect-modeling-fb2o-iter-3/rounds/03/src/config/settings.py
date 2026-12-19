"""Central configuration for paths and business constants."""
import os

PROJECT_ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", ".."))

FILE_PATHS = {
    "project_root": PROJECT_ROOT,
    "data_dir": os.path.join(PROJECT_ROOT, "data"),
    "db_file": os.path.join(PROJECT_ROOT, "data", "library.db"),
    "charts_dir": os.path.join(PROJECT_ROOT, "data", "charts"),
    "backup_dir": os.path.join(PROJECT_ROOT, "data", "backup"),
    "export_dir": os.path.join(PROJECT_ROOT, "data", "export"),
    "log_dir": os.path.join(PROJECT_ROOT, "logs"),
    "log_file": os.path.join(PROJECT_ROOT, "logs", "system.log"),
}

# Business constants
MAX_BORROW_LIMIT = 10         # maximum number of books a user may hold at once
LOAN_PERIOD_DAYS = 30         # default loan period
LOW_STOCK_THRESHOLD = 3       # stock below this value is reported as insufficient
BACKUP_INTERVAL_HOURS = 24    # automatic backup interval

# Database settings
DB_MODE = "sqlite"
DB_POOL_SIZE = 5
DB_TIMEOUT_SECONDS = 10


def ensure_directories():
    """Create all output directories. Returns False if creation fails."""
    try:
        for key in ("data_dir", "charts_dir", "backup_dir", "export_dir", "log_dir"):
            os.makedirs(FILE_PATHS[key], exist_ok=True)
        return True
    except OSError as exc:
        print(f"[WARN] Could not create output directories: {exc}")
        return False
