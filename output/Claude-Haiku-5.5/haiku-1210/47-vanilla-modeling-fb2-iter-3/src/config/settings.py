"""Global configuration: paths, business limits and constants."""
import os

BASE_DIR = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", ".."))
DATA_DIR = os.path.join(BASE_DIR, "data")
CHART_DIR = os.path.join(DATA_DIR, "charts")
BACKUP_DIR = os.path.join(DATA_DIR, "backup")
LOG_DIR = os.path.join(BASE_DIR, "logs")
DB_FILE = os.path.join(DATA_DIR, "library.db")
LOG_FILE = os.path.join(LOG_DIR, "system.log")

FILE_PATHS = {
    "log_dir": LOG_DIR,
    "log_file": LOG_FILE,
    "data_dir": DATA_DIR,
    "chart_dir": CHART_DIR,
    "backup_dir": BACKUP_DIR,
    "db_file": DB_FILE,
}

# Circulation rules
MAX_BORROW_REGULAR = 5
MAX_BORROW_ADMIN = 10
LOAN_DAYS = 30
LOW_STOCK_THRESHOLD = 3

# Backup schedule (seconds)
BACKUP_INTERVAL_SECONDS = 24 * 60 * 60

# Database settings
POOL_SIZE = 5
DB_CONNECT_TIMEOUT = 10

# Password rules
PASSWORD_MIN_LENGTH = 6
PASSWORD_MAX_LENGTH = 32


def ensure_directories() -> None:
    """Create the output directories if they do not exist yet."""
    for key in ("log_dir", "data_dir", "chart_dir", "backup_dir"):
        try:
            os.makedirs(FILE_PATHS[key], exist_ok=True)
        except OSError as exc:
            print(f"Warning: cannot create directory {FILE_PATHS[key]}: {exc}")


ensure_directories()
