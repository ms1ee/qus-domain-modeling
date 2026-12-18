"""Central configuration: paths and business constants."""
import os

SRC_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
ROOT_DIR = os.path.dirname(SRC_DIR)

DATA_DIR = os.path.join(ROOT_DIR, "data")
CHARTS_DIR = os.path.join(DATA_DIR, "charts")
BACKUP_DIR = os.path.join(DATA_DIR, "backup")
LOG_DIR = os.path.join(ROOT_DIR, "logs")
LOG_FILE = os.path.join(LOG_DIR, "system.log")
DB_FILE = os.path.join(DATA_DIR, "library.db")

FILE_PATHS = {
    "root_dir": ROOT_DIR,
    "data_dir": DATA_DIR,
    "charts_dir": CHARTS_DIR,
    "backup_dir": BACKUP_DIR,
    "log_dir": LOG_DIR,
    "log_file": LOG_FILE,
    "db_file": DB_FILE,
}

BORROW_LIMIT_USER = 5
BORROW_LIMIT_ADMIN = 10
LOAN_PERIOD_DAYS = 30
LOW_STOCK_THRESHOLD = 3
BACKUP_INTERVAL_SECONDS = 24 * 60 * 60
DB_POOL_SIZE = 5
CHART_RETENTION_DAYS = 30


def ensure_directories():
    """Create the output directories if they do not exist."""
    for key in ("data_dir", "charts_dir", "backup_dir", "log_dir"):
        try:
            os.makedirs(FILE_PATHS[key], exist_ok=True)
        except OSError:
            pass


ensure_directories()
