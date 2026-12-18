"""Global configuration: file locations and business constants."""
import datetime
import os
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parent.parent.parent
DATA_DIR = PROJECT_ROOT / "data"
LOG_DIR = PROJECT_ROOT / "logs"

FILE_PATHS = {
    "project_root": str(PROJECT_ROOT),
    "data_dir": str(DATA_DIR),
    "db_file": str(DATA_DIR / "library.db"),
    "chart_dir": str(DATA_DIR / "charts"),
    "backup_dir": str(DATA_DIR / "backup"),
    "export_dir": str(DATA_DIR / "export"),
    "log_dir": str(LOG_DIR),
    "operation_log": str(LOG_DIR / "operation.log"),
    "system_log": str(LOG_DIR / "system.log"),
}

LOAN_PERIOD_DAYS = 30
BORROW_LIMIT_USER = 5
BORROW_LIMIT_ADMIN = 10
MAX_COPIES_PER_USER_BOOK = 2
LOW_STOCK_THRESHOLD = 5
BACKUP_INTERVAL_SECONDS = 24 * 60 * 60
DB_POOL_SIZE = 5


def ensure_directories():
    """Create all output directories. Returns False if any directory could not be created."""
    all_ok = True
    for key in ("data_dir", "chart_dir", "backup_dir", "export_dir", "log_dir"):
        try:
            os.makedirs(FILE_PATHS[key], exist_ok=True)
        except OSError:
            all_ok = False
    return all_ok


def due_date_for(borrow_date):
    """Return the due date (YYYY-MM-DD) for a loan starting on borrow_date, or None if invalid."""
    try:
        start = datetime.date.fromisoformat(str(borrow_date)[:10])
    except ValueError:
        return None
    return (start + datetime.timedelta(days=LOAN_PERIOD_DAYS)).isoformat()


def is_overdue(due_date):
    """Return True if today is after the given due date (YYYY-MM-DD)."""
    return bool(due_date) and datetime.date.today().isoformat() > due_date
