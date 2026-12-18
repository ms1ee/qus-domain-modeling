"""Global configuration settings for the library management system."""
import os

SRC_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
PROJECT_ROOT = os.path.dirname(SRC_DIR)

DATA_DIR = os.path.join(PROJECT_ROOT, "data")
LOG_DIR = os.path.join(PROJECT_ROOT, "logs")

FILE_PATHS = {
    "project_root": PROJECT_ROOT,
    "data_dir": DATA_DIR,
    "db_file": os.path.join(DATA_DIR, "library.db"),
    "log_dir": LOG_DIR,
    "log_file": os.path.join(LOG_DIR, "system.log"),
    "charts_dir": os.path.join(DATA_DIR, "charts"),
    "backup_dir": os.path.join(DATA_DIR, "backup"),
    "export_dir": os.path.join(DATA_DIR, "export"),
}

# Business rules
MAX_BORROW_LIMIT = 2                  # maximum simultaneous loans per user
LOAN_PERIOD_DAYS = 30                 # default loan period
LOW_STOCK_THRESHOLD = 3               # stock below this is "insufficient"
MAX_RESERVATIONS_PER_BOOK = 5         # size limit of a reservation queue
MIN_PASSWORD_LENGTH = 6               # minimum password length (must also mix letters and digits)

# Infrastructure
DB_POOL_SIZE = 5
BACKUP_INTERVAL_SECONDS = 24 * 60 * 60


def ensure_directories() -> None:
    """Create output directories (data, charts, backup, logs, export)."""
    for key in ("data_dir", "log_dir", "charts_dir", "backup_dir", "export_dir"):
        try:
            os.makedirs(FILE_PATHS[key], exist_ok=True)
        except OSError as exc:
            print(f"Warning: could not create directory {FILE_PATHS[key]}: {exc}")


ensure_directories()
