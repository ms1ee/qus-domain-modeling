"""Global configuration settings for the Library Management System."""
import os
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parents[2]
DATA_DIR = PROJECT_ROOT / "data"
BACKUP_DIR = DATA_DIR / "backup"
CHART_DIR = DATA_DIR / "charts"
EXPORT_DIR = DATA_DIR / "export"
LOG_DIR = PROJECT_ROOT / "logs"

SQLITE_DB_PATH = DATA_DIR / "library.db"

FILE_PATHS = {
    "project_root": str(PROJECT_ROOT),
    "data_dir": str(DATA_DIR),
    "backup_dir": str(BACKUP_DIR),
    "chart_dir": str(CHART_DIR),
    "export_dir": str(EXPORT_DIR),
    "log_dir": str(LOG_DIR),
    "db_file": str(SQLITE_DB_PATH),
    "operation_log": str(LOG_DIR / "operation.log"),
    "system_log": str(LOG_DIR / "system.log"),
}

# Circulation rules
BORROW_LIMIT_USER = 5
BORROW_LIMIT_ADMIN = 10
MAX_COPIES_PER_USER_BOOK = 2
LOAN_PERIOD_DAYS = 30
LOW_STOCK_THRESHOLD = 5

# Database / backup settings
DB_POOL_SIZE = 5
DB_TIMEOUT_SECONDS = 10
BACKUP_INTERVAL_HOURS = 24

# Default administrator seeded on first start
DEFAULT_ADMIN_ID = "admin"
DEFAULT_ADMIN_PASSWORD = "admin123"
DEFAULT_ADMIN_NAME = "Administrator"


def ensure_directories():
    """Create the data, backup, chart, export and log directories if needed."""
    for directory in (DATA_DIR, BACKUP_DIR, CHART_DIR, EXPORT_DIR, LOG_DIR):
        try:
            os.makedirs(directory, exist_ok=True)
        except OSError:
            pass
    return True


ensure_directories()
