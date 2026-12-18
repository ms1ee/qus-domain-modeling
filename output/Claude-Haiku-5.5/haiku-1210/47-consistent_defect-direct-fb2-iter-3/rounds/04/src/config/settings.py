"""Global configuration settings for the Library Management System."""
import os

PROJECT_ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
DATA_DIR = os.path.join(PROJECT_ROOT, "data")

FILE_PATHS = {
    "project_root": PROJECT_ROOT,
    "data_dir": DATA_DIR,
    "backup_dir": os.path.join(DATA_DIR, "backup"),
    "charts_dir": os.path.join(DATA_DIR, "charts"),
    "export_dir": os.path.join(DATA_DIR, "export"),
    "log_dir": os.path.join(PROJECT_ROOT, "logs"),
    "database": os.path.join(DATA_DIR, "library.db"),
}

DB_PATH = FILE_PATHS["database"]
DB_POOL_SIZE = 5
DB_TIMEOUT_SECONDS = 10

# Borrowing rules (PRD sections 3.3.1 and 4.1.2 use 5 for regular users).
MAX_BORROW_REGULAR = 5
MAX_BORROW_ADMIN = 10
# PRD 4.1.2: "The same user cannot borrow the same book twice."
MAX_COPIES_PER_USER_PER_BOOK = 1
LOAN_PERIOD_DAYS = 30

LOW_STOCK_THRESHOLD = 5
BACKUP_INTERVAL_SECONDS = 24 * 60 * 60

MIN_PASSWORD_LENGTH = 6
MAX_PASSWORD_LENGTH = 40


def ensure_directories():
    """Create the output directories (data, backup, charts, export, logs) if missing."""
    for key in ("data_dir", "backup_dir", "charts_dir", "export_dir", "log_dir"):
        try:
            os.makedirs(FILE_PATHS[key], exist_ok=True)
        except OSError as exc:
            print(f"Warning: could not create directory {FILE_PATHS[key]}: {exc}")
