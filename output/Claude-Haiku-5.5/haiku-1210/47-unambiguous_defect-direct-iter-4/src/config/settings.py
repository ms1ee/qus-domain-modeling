"""Application-wide settings and file locations."""
import os
from pathlib import Path

SRC_DIR = Path(__file__).resolve().parent.parent
PROJECT_ROOT = SRC_DIR.parent

APP_NAME = "Library Management System"
APP_VERSION = "1.0.0"

DATA_DIR = PROJECT_ROOT / "data"
CHARTS_DIR = DATA_DIR / "charts"
BACKUP_DIR = DATA_DIR / "backup"
LOG_DIR = PROJECT_ROOT / "logs"
DB_FILE = DATA_DIR / "library.db"
LOG_FILE = LOG_DIR / "system.log"

FILE_PATHS = {
    "project_root": str(PROJECT_ROOT),
    "data_dir": str(DATA_DIR),
    "charts_dir": str(CHARTS_DIR),
    "backup_dir": str(BACKUP_DIR),
    "log_dir": str(LOG_DIR),
    "log_file": str(LOG_FILE),
    "db_file": str(DB_FILE),
}

# Circulation rules
LOAN_PERIOD_DAYS = 30
MAX_BORROW_REGULAR = 5
MAX_BORROW_ADMIN = 10
LOW_STOCK_THRESHOLD = 3

# Backup and database settings
BACKUP_INTERVAL_SECONDS = 24 * 60 * 60
BACKUP_KEEP_COUNT = 10
DB_POOL_SIZE = 5
DB_TIMEOUT_SECONDS = 10


def ensure_directories() -> bool:
    """Create the output directories (data, charts, backup, logs). Returns True on success."""
    success = True
    for key in ("data_dir", "charts_dir", "backup_dir", "log_dir"):
        try:
            os.makedirs(FILE_PATHS[key], exist_ok=True)
        except OSError:
            success = False
    return success


ensure_directories()
