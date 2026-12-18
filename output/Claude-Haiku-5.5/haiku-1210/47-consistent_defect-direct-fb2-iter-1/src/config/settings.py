"""Global configuration: paths and business constants."""
import os

BASE_DIR = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

DATA_DIR = os.path.join(BASE_DIR, "data")
BACKUP_DIR = os.path.join(DATA_DIR, "backup")
CHARTS_DIR = os.path.join(DATA_DIR, "charts")
EXPORT_DIR = os.path.join(DATA_DIR, "export")
LOG_DIR = os.path.join(BASE_DIR, "logs")
DB_FILE = os.path.join(DATA_DIR, "library.db")

FILE_PATHS = {
    "base_dir": BASE_DIR,
    "data_dir": DATA_DIR,
    "backup_dir": BACKUP_DIR,
    "charts_dir": CHARTS_DIR,
    "export_dir": EXPORT_DIR,
    "log_dir": LOG_DIR,
    "db_file": DB_FILE,
}

# Circulation constraints
MAX_BORROW_REGULAR = 5
MAX_BORROW_ADMIN = 10
# Section 4.1.2: the same user cannot borrow the same book twice.
MAX_COPIES_PER_USER = 1
LOAN_PERIOD_DAYS = 30

# Inventory warning threshold (books with fewer copies are reported)
LOW_STOCK_THRESHOLD = 5

# Backup scheduling
BACKUP_INTERVAL_SECONDS = 24 * 60 * 60

DB_POOL_SIZE = 5


def ensure_directories():
    """Create the output directories used by the program."""
    for key in ("data_dir", "backup_dir", "charts_dir", "export_dir", "log_dir"):
        try:
            os.makedirs(FILE_PATHS[key], exist_ok=True)
        except OSError:
            pass


ensure_directories()
