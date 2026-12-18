"""Application-wide configuration constants and file locations."""
import os
from pathlib import Path

BASE_DIR = Path(__file__).resolve().parents[2]
DATA_DIR = BASE_DIR / "data"
LOG_DIR = BASE_DIR / "logs"

FILE_PATHS = {
    "base_dir": str(BASE_DIR),
    "data_dir": str(DATA_DIR),
    "db_file": str(DATA_DIR / "library.db"),
    "backup_dir": str(DATA_DIR / "backup"),
    "charts_dir": str(DATA_DIR / "charts"),
    "export_dir": str(DATA_DIR / "export"),
    "log_dir": str(LOG_DIR),
    "log_file": str(LOG_DIR / "system.log"),
}

DB_POOL_SIZE = 5
LOAN_PERIOD_DAYS = 30
USER_BORROW_LIMIT = 5
ADMIN_BORROW_LIMIT = 10
LOW_STOCK_THRESHOLD = 3
MAX_STOCK = 100000
AUTO_BACKUP_INTERVAL_SECONDS = 24 * 60 * 60
CHART_RETENTION_DAYS = 7

DEFAULT_ADMIN_ID = "admin"
DEFAULT_ADMIN_NAME = "Administrator"
DEFAULT_ADMIN_PASSWORD = "admin123"


def ensure_directories() -> None:
    """Create the data, backup, chart, export and log directories if missing."""
    for key in ("data_dir", "backup_dir", "charts_dir", "export_dir", "log_dir"):
        try:
            os.makedirs(FILE_PATHS[key], exist_ok=True)
        except OSError as exc:
            print(f"Warning: cannot create directory {FILE_PATHS[key]}: {exc}")
