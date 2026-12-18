"""Global configuration values and directory helpers."""
import os
from pathlib import Path

SRC_DIR = Path(__file__).resolve().parents[1]
ROOT_DIR = Path(__file__).resolve().parents[2]

FILE_PATHS = {
    "root_dir": str(ROOT_DIR),
    "data_dir": str(ROOT_DIR / "data"),
    "db_file": str(ROOT_DIR / "data" / "library.db"),
    "chart_dir": str(ROOT_DIR / "data" / "charts"),
    "backup_dir": str(ROOT_DIR / "data" / "backup"),
    "export_dir": str(ROOT_DIR / "data" / "export"),
    "log_dir": str(ROOT_DIR / "logs"),
}

MAX_BORROW_LIMIT = 5
LOAN_PERIOD_DAYS = 30
LOW_STOCK_THRESHOLD = 3
MAX_RESERVATIONS_PER_BOOK = 5
BACKUP_INTERVAL_HOURS = 24
DB_POOL_SIZE = 5
DB_TIMEOUT_SECONDS = 10

DEFAULT_ADMIN_ID = "admin"
DEFAULT_ADMIN_NAME = "Administrator"
DEFAULT_ADMIN_PASSWORD = "admin123"


def ensure_directories():
    """Create the data, chart, backup, export and log directories. Returns False on failure."""
    for key in ("data_dir", "chart_dir", "backup_dir", "export_dir", "log_dir"):
        try:
            os.makedirs(FILE_PATHS[key], exist_ok=True)
        except OSError:
            return False
    return True
