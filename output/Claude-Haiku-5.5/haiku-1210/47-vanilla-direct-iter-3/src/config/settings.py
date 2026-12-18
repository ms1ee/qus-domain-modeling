"""Global application settings and file locations."""
import os

BASE_DIR = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
DATA_DIR = os.path.join(BASE_DIR, "data")
LOG_DIR = os.path.join(BASE_DIR, "logs")
CHARTS_DIR = os.path.join(DATA_DIR, "charts")
BACKUP_DIR = os.path.join(DATA_DIR, "backup")
DATABASE_PATH = os.path.join(DATA_DIR, "library.db")
LOG_FILE = os.path.join(LOG_DIR, "system.log")

FILE_PATHS = {
    "data_dir": DATA_DIR,
    "log_dir": LOG_DIR,
    "log_file": LOG_FILE,
    "charts_dir": CHARTS_DIR,
    "backup_dir": BACKUP_DIR,
    "database": DATABASE_PATH,
    "export_dir": os.path.join(DATA_DIR, "exports"),
}

MAX_BORROW_USER = 5
MAX_BORROW_ADMIN = 10
LOAN_PERIOD_DAYS = 30
LOW_STOCK_THRESHOLD = 3
BACKUP_INTERVAL_HOURS = 24
DB_POOL_SIZE = 5
DB_TIMEOUT_SECONDS = 10

DEFAULT_ADMIN_ID = "admin"
DEFAULT_ADMIN_PASSWORD = "admin123"
DEFAULT_ADMIN_NAME = "Administrator"
