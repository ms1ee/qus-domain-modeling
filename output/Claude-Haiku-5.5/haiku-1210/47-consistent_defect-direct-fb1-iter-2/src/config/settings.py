"""Application-wide configuration settings and directory setup."""
import os

SRC_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
PROJECT_ROOT = os.path.dirname(SRC_DIR)
DATA_DIR = os.path.join(PROJECT_ROOT, "data")

FILE_PATHS = {
    "project_root": PROJECT_ROOT,
    "data_dir": DATA_DIR,
    "database": os.path.join(DATA_DIR, "library.db"),
    "backup_dir": os.path.join(DATA_DIR, "backup"),
    "charts_dir": os.path.join(DATA_DIR, "charts"),
    "export_dir": os.path.join(DATA_DIR, "export"),
    "log_dir": os.path.join(PROJECT_ROOT, "logs"),
}

# Circulation rules
MAX_BORROW_REGULAR = 5
MAX_BORROW_ADMIN = 10
MAX_COPIES_PER_BOOK = 2
LOAN_PERIOD_DAYS = 30

# Inventory rules
LOW_STOCK_THRESHOLD = 5

# Infrastructure
DB_POOL_SIZE = 5
BACKUP_INTERVAL_HOURS = 24


def ensure_directories():
    """Create the output directories used by the application."""
    for key, path in FILE_PATHS.items():
        if key == "database":
            continue
        try:
            os.makedirs(path, exist_ok=True)
        except OSError as exc:
            print(f"Warning: could not create directory {path}: {exc}")


ensure_directories()
