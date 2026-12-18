"""Application-wide configuration: paths, business limits and constants."""

import os

APP_NAME = "Library Management System"
APP_VERSION = "1.0.0"

# src/config/settings.py -> project root is three levels up.
BASE_DIR = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

FILE_PATHS = {
    "base_dir": BASE_DIR,
    "data_dir": os.path.join(BASE_DIR, "data"),
    "db_path": os.path.join(BASE_DIR, "data", "library.db"),
    "charts_dir": os.path.join(BASE_DIR, "data", "charts"),
    "backup_dir": os.path.join(BASE_DIR, "data", "backup"),
    "export_dir": os.path.join(BASE_DIR, "data", "export"),
    "log_dir": os.path.join(BASE_DIR, "logs"),
    "operation_log": os.path.join(BASE_DIR, "logs", "operation.log"),
    "system_log": os.path.join(BASE_DIR, "logs", "system.log"),
}

# Circulation rules
MAX_BORROW_REGULAR = 5
MAX_BORROW_ADMIN = 10
# PRD 4.1.2: the same user cannot borrow the same book twice (one active copy).
MAX_COPIES_PER_USER_PER_BOOK = 1
LOAN_PERIOD_DAYS = 30
MAX_RESERVATIONS_PER_BOOK = 10

# Inventory rules
LOW_STOCK_THRESHOLD = 5

# Infrastructure
DB_POOL_SIZE = 5
BACKUP_INTERVAL_SECONDS = 24 * 60 * 60


def ensure_directories() -> None:
    """Create all output directories used by the application."""
    for key in ("data_dir", "charts_dir", "backup_dir", "export_dir", "log_dir"):
        os.makedirs(FILE_PATHS[key], exist_ok=True)
