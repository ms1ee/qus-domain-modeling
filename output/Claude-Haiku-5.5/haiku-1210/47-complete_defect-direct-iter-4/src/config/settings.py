"""Global application settings and filesystem layout."""
import os

ROOT_DIR = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
DATA_DIR = os.path.join(ROOT_DIR, "data")
CHARTS_DIR = os.path.join(DATA_DIR, "charts")
BACKUP_DIR = os.path.join(DATA_DIR, "backup")
EXPORT_DIR = os.path.join(DATA_DIR, "export")
LOG_DIR = os.path.join(ROOT_DIR, "logs")
LOG_FILE = os.path.join(LOG_DIR, "system.log")
DB_FILE = os.path.join(DATA_DIR, "library.db")

FILE_PATHS = {
    "root_dir": ROOT_DIR,
    "data_dir": DATA_DIR,
    "charts_dir": CHARTS_DIR,
    "backup_dir": BACKUP_DIR,
    "export_dir": EXPORT_DIR,
    "log_dir": LOG_DIR,
    "log_file": LOG_FILE,
    "db_file": DB_FILE,
}

# Circulation rules
MAX_BORROW_LIMIT = 5
LOAN_PERIOD_DAYS = 30
LOW_STOCK_THRESHOLD = 3

# Backup and database settings
AUTO_BACKUP_INTERVAL_SECONDS = 24 * 60 * 60
DB_POOL_SIZE = 5
DB_TIMEOUT_SECONDS = 10

# Default administrator created on first initialization
DEFAULT_ADMIN_ID = "admin"
DEFAULT_ADMIN_PASSWORD = "admin123"
DEFAULT_ADMIN_NAME = "Administrator"

# Maximum accepted length of any single console input
MAX_INPUT_LENGTH = 200


def ensure_directories():
    """Create the output directories used by the system."""
    for path in (DATA_DIR, CHARTS_DIR, BACKUP_DIR, EXPORT_DIR, LOG_DIR):
        try:
            os.makedirs(path, exist_ok=True)
        except OSError as exc:
            print(f"Warning: could not create directory {path}: {exc}")


ensure_directories()
