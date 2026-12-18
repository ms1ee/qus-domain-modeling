"""Global configuration settings for the library management system."""
import os
from pathlib import Path

ROOT_DIR = Path(__file__).resolve().parents[2]
DATA_DIR = ROOT_DIR / "data"
LOG_DIR = ROOT_DIR / "logs"

FILE_PATHS = {
    "root_dir": str(ROOT_DIR),
    "data_dir": str(DATA_DIR),
    "db_file": str(DATA_DIR / "library.db"),
    "charts_dir": str(DATA_DIR / "charts"),
    "backup_dir": str(DATA_DIR / "backup"),
    "export_dir": str(DATA_DIR / "export"),
    "log_dir": str(LOG_DIR),
    "log_file": str(LOG_DIR / "system.log"),
}

LOAN_PERIOD_DAYS = 30
USER_BORROW_LIMIT = 3
ADMIN_BORROW_LIMIT = 10
LOW_STOCK_THRESHOLD = 3
BACKUP_INTERVAL_HOURS = 24
CHART_RETENTION_DAYS = 7
POOL_SIZE = 5
DB_TIMEOUT_SECONDS = 10
PASSWORD_MIN_LENGTH = 6
PASSWORD_MAX_LENGTH = 32


def ensure_directories() -> bool:
    """Create all output directories (data, charts, backup, export, logs)."""
    try:
        for key in ("data_dir", "charts_dir", "backup_dir", "export_dir", "log_dir"):
            os.makedirs(FILE_PATHS[key], exist_ok=True)
        return True
    except OSError:
        return False
