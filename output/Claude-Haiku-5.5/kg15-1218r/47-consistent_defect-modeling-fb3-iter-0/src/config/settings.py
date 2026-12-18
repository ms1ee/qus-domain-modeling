"""Global configuration: file paths, business constants and directory setup."""
import os

ROOT_DIR = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
DATA_DIR = os.path.join(ROOT_DIR, "data")

FILE_PATHS = {
    "root_dir": ROOT_DIR,
    "data_dir": DATA_DIR,
    "database": os.path.join(DATA_DIR, "library.db"),
    "backup_dir": os.path.join(DATA_DIR, "backup"),
    "image_dir": os.path.join(DATA_DIR, "images"),
    "export_dir": os.path.join(DATA_DIR, "export"),
    "log_dir": os.path.join(ROOT_DIR, "logs"),
}

# Circulation business rules
MAX_BORROW_REGULAR = 5
MAX_BORROW_ADMIN = 10
MAX_SAME_BOOK_BORROW = 2
LOAN_PERIOD_DAYS = 30

# Inventory and maintenance
LOW_STOCK_THRESHOLD = 5
BACKUP_INTERVAL_HOURS = 24
POOL_SIZE = 5
DATE_FORMAT = "%Y-%m-%d"

# Default administrator created on first initialization
DEFAULT_ADMIN_ID = "admin"
DEFAULT_ADMIN_NAME = "Administrator"
DEFAULT_ADMIN_PASSWORD = "admin123"


def ensure_directories():
    """Create all output directories used by the program."""
    for key in ("data_dir", "backup_dir", "image_dir", "export_dir", "log_dir"):
        try:
            os.makedirs(FILE_PATHS[key], exist_ok=True)
        except OSError as exc:
            print(f"[warning] Could not create directory {FILE_PATHS[key]}: {exc}")
