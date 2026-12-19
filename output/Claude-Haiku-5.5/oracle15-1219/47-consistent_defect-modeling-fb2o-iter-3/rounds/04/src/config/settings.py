"""Global configuration settings for the Library Management System."""
import os

SRC_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
BASE_DIR = os.path.dirname(SRC_DIR)
DATA_DIR = os.path.join(BASE_DIR, "data")
LOG_DIR = os.path.join(BASE_DIR, "logs")

FILE_PATHS = {
    "base_dir": BASE_DIR,
    "data_dir": DATA_DIR,
    "db_file": os.path.join(DATA_DIR, "library.db"),
    "charts_dir": os.path.join(DATA_DIR, "charts"),
    "backup_dir": os.path.join(DATA_DIR, "backup"),
    "export_dir": os.path.join(DATA_DIR, "export"),
    "log_dir": LOG_DIR,
}

# Circulation rules
MAX_BORROW_REGULAR = 5          # regular users: max simultaneous loans
MAX_BORROW_ADMIN = 10           # administrators: max simultaneous loans
MAX_COPIES_PER_USER = 1         # a user may hold only one copy of the same book at a time
LOAN_PERIOD_DAYS = 30           # default loan period

# Inventory rules
LOW_STOCK_THRESHOLD = 5         # books with stock below this are reported

# Maintenance
BACKUP_INTERVAL_HOURS = 24
CHART_RETENTION_DAYS = 7

# Database
DB_POOL_SIZE = 5
DB_TIMEOUT_SECONDS = 10


def ensure_directories() -> bool:
    """Create all output directories. Returns False if any could not be created."""
    ok = True
    for key in ("data_dir", "charts_dir", "backup_dir", "export_dir", "log_dir"):
        try:
            os.makedirs(FILE_PATHS[key], exist_ok=True)
        except OSError as exc:
            print(f"[WARNING] Could not create directory {FILE_PATHS[key]}: {exc}")
            ok = False
    return ok
