"""Central configuration for the library management system."""

import os

DATABASE_PATH = os.path.join("data", "library.db")
DB_POOL_SIZE = 5
DB_TIMEOUT_SECONDS = 10

FILE_PATHS = {
    "data_dir": "data",
    "log_dir": "logs",
    "charts_dir": os.path.join("data", "charts"),
    "backup_dir": os.path.join("data", "backup"),
    "export_dir": os.path.join("data", "export"),
}

BORROW_LIMITS = {"user": 5, "admin": 10}
# PRD 4.1.2: "The same user cannot borrow the same book twice."
MAX_COPIES_PER_BOOK = 1
LOAN_PERIOD_DAYS = 30
LOW_STOCK_THRESHOLD = 5
BACKUP_INTERVAL_HOURS = 24
PASSWORD_MIN_LENGTH = 6
# PRD 3.2.1: passwords are 6-32 characters.
PASSWORD_MAX_LENGTH = 32


def ensure_directories() -> None:
    """Create all output directories used by the system."""
    for path in FILE_PATHS.values():
        os.makedirs(path, exist_ok=True)
