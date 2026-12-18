"""Application settings and file-system paths."""

import os
from pathlib import Path

APP_NAME = "Library Management System"
APP_VERSION = "1.0.0"

ROOT_DIR = Path(__file__).resolve().parents[2]
_DATA_DIR = ROOT_DIR / "data"
_LOG_DIR = ROOT_DIR / "logs"

FILE_PATHS = {
    "root_dir": str(ROOT_DIR),
    "data_dir": str(_DATA_DIR),
    "db_file": str(_DATA_DIR / "library.db"),
    "backup_dir": str(_DATA_DIR / "backup"),
    "chart_dir": str(_DATA_DIR / "charts"),
    "export_dir": str(_DATA_DIR / "export"),
    "log_dir": str(_LOG_DIR),
    "operation_log": str(_LOG_DIR / "operation.log"),
    "system_log": str(_LOG_DIR / "system.log"),
}

# Circulation business constraints
BORROW_LIMIT_USER = 5
BORROW_LIMIT_ADMIN = 10
MAX_COPIES_PER_USER_PER_BOOK = 2
LOAN_PERIOD_DAYS = 30
LOW_STOCK_THRESHOLD = 5

# Database settings
DB_POOL_SIZE = 5
DB_TIMEOUT_SECONDS = 10.0
BACKUP_INTERVAL_SECONDS = 24 * 60 * 60

# Default administrator created on first initialization (change the password after first login)
DEFAULT_ADMIN_ID = "admin"
DEFAULT_ADMIN_NAME = "Administrator"
DEFAULT_ADMIN_PASSWORD = "admin123"


def ensure_directories() -> bool:
    """Create the output directories (data, backup, charts, exports, logs)."""
    try:
        for key in ("data_dir", "backup_dir", "chart_dir", "export_dir", "log_dir"):
            os.makedirs(FILE_PATHS[key], exist_ok=True)
        return True
    except OSError as exc:
        print(f"Warning: cannot create output directories: {exc}")
        return False
