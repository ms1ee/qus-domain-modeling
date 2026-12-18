"""Global configuration settings for the library management system."""
import os
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parent.parent.parent
DATA_DIR = PROJECT_ROOT / "data"
LOG_DIR = PROJECT_ROOT / "logs"

FILE_PATHS = {
    "project_root": str(PROJECT_ROOT),
    "data_dir": str(DATA_DIR),
    "db_file": str(DATA_DIR / "library.db"),
    "charts_dir": str(DATA_DIR / "charts"),
    "backup_dir": str(DATA_DIR / "backup"),
    "export_dir": str(DATA_DIR / "exports"),
    "log_dir": str(LOG_DIR),
    "log_file": str(LOG_DIR / "system.log"),
    "sample_data": str(DATA_DIR / "sample_data.json"),
}

DB_POOL_SIZE = 5
DB_TIMEOUT_SECONDS = 10.0

BORROW_LIMIT_USER = 5
BORROW_LIMIT_ADMIN = 10
LOAN_PERIOD_DAYS = 30
LOW_STOCK_THRESHOLD = 3

AUTO_BACKUP_INTERVAL_SECONDS = 24 * 60 * 60

STUDENT_ID_MAX_LENGTH = 20
PASSWORD_MIN_LENGTH = 6
PASSWORD_MAX_LENGTH = 32

DEFAULT_ADMIN_ID = "admin"
DEFAULT_ADMIN_NAME = "Administrator"
DEFAULT_ADMIN_PASSWORD = "admin123"


def ensure_directories():
    """Create output directories (data, charts, backup, exports, logs). Returns False on failure."""
    try:
        for key in ("data_dir", "charts_dir", "backup_dir", "export_dir", "log_dir"):
            os.makedirs(FILE_PATHS[key], exist_ok=True)
        return True
    except OSError:
        return False
