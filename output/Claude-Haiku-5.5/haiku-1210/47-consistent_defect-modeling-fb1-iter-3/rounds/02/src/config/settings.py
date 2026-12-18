"""Global configuration for the Library Management System."""
import os
from pathlib import Path

BASE_DIR = Path(__file__).resolve().parents[2]
DATA_DIR = BASE_DIR / "data"
LOG_DIR = BASE_DIR / "logs"

FILE_PATHS = {
    "base_dir": str(BASE_DIR),
    "data_dir": str(DATA_DIR),
    "backup_dir": str(DATA_DIR / "backup"),
    "charts_dir": str(DATA_DIR / "charts"),
    "export_dir": str(DATA_DIR / "export"),
    "log_dir": str(LOG_DIR),
    "operation_log": str(LOG_DIR / "operation.log"),
    "system_log": str(LOG_DIR / "system.log"),
    "sqlite_db": str(DATA_DIR / "library.db"),
}

SQLITE_DB_PATH = FILE_PATHS["sqlite_db"]
DB_TIMEOUT_SECONDS = 10
DB_POOL_SIZE = 5

MAX_BORROW_USER = 5
MAX_BORROW_ADMIN = 10
MAX_COPIES_PER_BOOK = 2
LOAN_PERIOD_DAYS = 30
LOW_STOCK_THRESHOLD = 5
BACKUP_INTERVAL_SECONDS = 24 * 60 * 60

ADMIN_DEFAULT_ID = "admin"
ADMIN_DEFAULT_PASSWORD = "admin123"
CANCEL_WORD = "/cancel"


def ensure_directories() -> bool:
    """Create the output directories used by the system. Returns False on failure."""
    try:
        for key in ("data_dir", "backup_dir", "charts_dir", "export_dir", "log_dir"):
            os.makedirs(FILE_PATHS[key], exist_ok=True)
        return True
    except OSError as exc:
        print(f"Warning: could not create output directories: {exc}")
        return False
