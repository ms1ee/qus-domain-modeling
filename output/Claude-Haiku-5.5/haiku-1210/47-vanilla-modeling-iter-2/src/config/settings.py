"""Application-wide configuration constants."""
import os

DATA_DIR = "data"
DATABASE_PATH = os.path.join(DATA_DIR, "library.db")
CHART_DIR = os.path.join(DATA_DIR, "charts")
BACKUP_DIR = os.path.join(DATA_DIR, "backup")
LOG_DIR = "logs"
LOG_FILE = os.path.join(LOG_DIR, "system.log")

FILE_PATHS = {
    "data_dir": DATA_DIR,
    "database": DATABASE_PATH,
    "chart_dir": CHART_DIR,
    "backup_dir": BACKUP_DIR,
    "log_dir": LOG_DIR,
    "log_file": LOG_FILE,
}

DATABASE_MODE = "sqlite"
POOL_SIZE = 5
DB_TIMEOUT_SECONDS = 10.0
LOAN_DAYS = 30
MAX_BORROW_USER = 5
MAX_BORROW_ADMIN = 10
LOW_STOCK_THRESHOLD = 3
BACKUP_INTERVAL_SECONDS = 24 * 60 * 60

# Default administrator created on first start-up. Change the password after first login.
DEFAULT_ADMIN_ID = "admin"
DEFAULT_ADMIN_NAME = "Administrator"
DEFAULT_ADMIN_PASSWORD = "admin123"
