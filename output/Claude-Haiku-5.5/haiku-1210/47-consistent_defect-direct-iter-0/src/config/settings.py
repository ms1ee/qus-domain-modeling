"""Global configuration settings for the Library Management System."""
import os
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parents[2]
DATA_DIR = PROJECT_ROOT / "data"
LOG_DIR = PROJECT_ROOT / "logs"

FILE_PATHS = {
    "project_root": str(PROJECT_ROOT),
    "data_dir": str(DATA_DIR),
    "backup_dir": str(DATA_DIR / "backup"),
    "chart_dir": str(DATA_DIR / "charts"),
    "export_dir": str(DATA_DIR / "export"),
    "log_dir": str(LOG_DIR),
    "db_file": str(DATA_DIR / "library.db"),
    "operation_log": str(LOG_DIR / "operation.log"),
    "system_log": str(LOG_DIR / "system.log"),
}

# Business rules
MAX_BORROW_REGULAR = 5
MAX_BORROW_ADMIN = 10
MAX_COPIES_PER_USER_PER_BOOK = 2
LOAN_PERIOD_DAYS = 30
LOW_STOCK_THRESHOLD = 5
AUTO_BACKUP_INTERVAL_SECONDS = 24 * 60 * 60

# Database
DB_POOL_SIZE = 5

# Default administrator created on first initialisation
DEFAULT_ADMIN_ID = "admin"
DEFAULT_ADMIN_PASSWORD = "admin123"

APP_VERSION = "1.0.0"


def ensure_directories():
    """Create the output directories used by the system (data, logs, backups, charts)."""
    for key in ("data_dir", "backup_dir", "chart_dir", "export_dir", "log_dir"):
        try:
            os.makedirs(FILE_PATHS[key], exist_ok=True)
        except OSError:
            pass


ensure_directories()
