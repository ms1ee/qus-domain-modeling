"""Application-wide configuration: paths, database and business-rule settings."""

import os

BASE_DIR = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
DATA_DIR = os.path.join(BASE_DIR, "data")
CHARTS_DIR = os.path.join(DATA_DIR, "charts")
BACKUP_DIR = os.path.join(DATA_DIR, "backup")
EXPORT_DIR = os.path.join(DATA_DIR, "export")
LOG_DIR = os.path.join(BASE_DIR, "logs")
LOG_FILE = os.path.join(LOG_DIR, "system.log")
DB_PATH = os.path.join(DATA_DIR, "library.db")

FILE_PATHS = {
    "base_dir": BASE_DIR,
    "data_dir": DATA_DIR,
    "charts_dir": CHARTS_DIR,
    "backup_dir": BACKUP_DIR,
    "export_dir": EXPORT_DIR,
    "log_dir": LOG_DIR,
    "log_file": LOG_FILE,
    "db_path": DB_PATH,
}

for _directory in (DATA_DIR, CHARTS_DIR, BACKUP_DIR, EXPORT_DIR, LOG_DIR):
    try:
        os.makedirs(_directory, exist_ok=True)
    except OSError:
        pass

DB_MODE = "sqlite"
DB_TIMEOUT = 10
POOL_SIZE = 5
MAX_BORROW_LIMIT = 3
LOAN_PERIOD_DAYS = 30
LOW_STOCK_THRESHOLD = 3
BACKUP_INTERVAL_HOURS = 24
DATE_FORMAT = "%Y-%m-%d"
