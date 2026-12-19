"""Global configuration settings for the library management system."""
import os

SRC_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
ROOT_DIR = os.path.dirname(SRC_DIR)

DATA_DIR = os.path.join(ROOT_DIR, "data")
BACKUP_DIR = os.path.join(DATA_DIR, "backup")
CHART_DIR = os.path.join(DATA_DIR, "charts")
LOG_DIR = os.path.join(ROOT_DIR, "logs")
DB_FILE_PATH = os.path.join(DATA_DIR, "library.db")

FILE_PATHS = {
    "root_dir": ROOT_DIR,
    "data_dir": DATA_DIR,
    "backup_dir": BACKUP_DIR,
    "chart_dir": CHART_DIR,
    "log_dir": LOG_DIR,
    "db_file": DB_FILE_PATH,
    "operation_log": os.path.join(LOG_DIR, "operation.log"),
    "system_log": os.path.join(LOG_DIR, "system.log"),
}

# Circulation rules
LOAN_PERIOD_DAYS = 30
MAX_BORROW_REGULAR = 5
MAX_BORROW_ADMIN = 10

# Inventory warnings
LOW_STOCK_THRESHOLD = 5          # statistics list: stock quantity less than 5
INVENTORY_WARNING_THRESHOLD = 3  # inventory warning mechanism

# Backup and charts
BACKUP_INTERVAL_HOURS = 24
CHART_RETENTION_DAYS = 7

# Default administrator created on first initialisation
DEFAULT_ADMIN_ID = "admin"
DEFAULT_ADMIN_PASSWORD = "admin123"
DEFAULT_ADMIN_NAME = "Administrator"


def ensure_directories():
    """Create the data, backup, chart and log directories if needed."""
    try:
        for key in ("data_dir", "backup_dir", "chart_dir", "log_dir"):
            os.makedirs(FILE_PATHS[key], exist_ok=True)
        return True
    except OSError as exc:
        print(f"Warning: could not create output directories: {exc}")
        return False


ensure_directories()
