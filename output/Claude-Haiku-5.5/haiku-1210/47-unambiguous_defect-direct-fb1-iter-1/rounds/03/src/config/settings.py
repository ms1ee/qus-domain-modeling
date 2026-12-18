"""Application-wide settings and filesystem layout.

Paths are resolved relative to the project root (the parent of src/).
"""
import os

CONFIG_DIR = os.path.dirname(os.path.abspath(__file__))
SRC_DIR = os.path.dirname(CONFIG_DIR)
BASE_DIR = os.path.dirname(SRC_DIR)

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
    "log_file": os.path.join(LOG_DIR, "system.log"),
}

DB_MODE = "sqlite"
DB_PATH = FILE_PATHS["db_file"]
DB_POOL_SIZE = 5
DB_TIMEOUT_SECONDS = 10

# Borrowing limits per account type (administrators may borrow more).
BORROW_LIMITS = {"user": 5, "admin": 10}
LOAN_PERIOD_DAYS = 30
LOW_STOCK_THRESHOLD = 3
BACKUP_INTERVAL_HOURS = 24
CHART_RETENTION_DAYS = 30

# Account created automatically when the user table is empty.
DEFAULT_ADMIN = {
    "student_id": "admin",
    "name": "Administrator",
    "password": "admin123",
}


def ensure_directories():
    """Create the data, backup, chart, export and log directories if missing."""
    for key in ("data_dir", "backup_dir", "charts_dir", "export_dir", "log_dir"):
        os.makedirs(FILE_PATHS[key], exist_ok=True)
