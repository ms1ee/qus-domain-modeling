"""Application-wide configuration settings and output directory setup."""

import os

SRC_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
PROJECT_ROOT = os.path.dirname(SRC_DIR)

DATA_DIR = os.path.join(PROJECT_ROOT, "data")

FILE_PATHS = {
    "project_root": PROJECT_ROOT,
    "data_dir": DATA_DIR,
    "database": os.path.join(DATA_DIR, "library.db"),
    "charts": os.path.join(DATA_DIR, "charts"),
    "backup": os.path.join(DATA_DIR, "backup"),
    "export": os.path.join(DATA_DIR, "export"),
    "log_dir": os.path.join(PROJECT_ROOT, "logs"),
}

# Circulation business rules
BORROW_LIMITS = {"user": 5, "admin": 10}
LOAN_PERIOD_DAYS = 30
LOW_STOCK_THRESHOLD = 3

# Backup and database settings
BACKUP_INTERVAL_SECONDS = 24 * 60 * 60
DB_POOL_SIZE = 5

# Default administrator account created when no administrator exists
DEFAULT_ADMIN = {
    "student_id": "admin",
    "name": "Administrator",
    "password": "admin123",
}


def ensure_directories():
    """Create the output directories used by the system if they are missing."""
    for key in ("data_dir", "charts", "backup", "export", "log_dir"):
        try:
            os.makedirs(FILE_PATHS[key], exist_ok=True)
        except OSError as exc:
            print(f"Warning: could not create directory {FILE_PATHS[key]}: {exc}")


ensure_directories()
