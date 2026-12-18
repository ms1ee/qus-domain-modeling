"""Global configuration for the Library Management System.

All paths are resolved relative to the project root (the parent of ``src``),
so the program works regardless of the directory it is started from.
"""

import os
from pathlib import Path

SRC_DIR = Path(__file__).resolve().parent.parent
ROOT_DIR = SRC_DIR.parent
DATA_DIR = ROOT_DIR / "data"
BACKUP_DIR = DATA_DIR / "backup"
CHARTS_DIR = DATA_DIR / "charts"
EXPORT_DIR = DATA_DIR / "export"
LOG_DIR = ROOT_DIR / "logs"

FILE_PATHS = {
    "root_dir": str(ROOT_DIR),
    "data_dir": str(DATA_DIR),
    "backup_dir": str(BACKUP_DIR),
    "charts_dir": str(CHARTS_DIR),
    "export_dir": str(EXPORT_DIR),
    "log_dir": str(LOG_DIR),
    "log_file": str(LOG_DIR / "system.log"),
    "db_file": str(DATA_DIR / "library.db"),
}

DB_SETTINGS = {
    "pool_size": 5,
    "timeout_seconds": 10,
}

BUSINESS_RULES = {
    "max_loans_user": 5,
    "max_loans_admin": 10,
    "loan_period_days": 30,
    "low_stock_threshold": 3,
    "auto_backup_interval_seconds": 24 * 60 * 60,
    "chart_retention_days": 30,
}


def ensure_directories() -> bool:
    """Create the data, backup, chart, export and log directories if missing."""
    try:
        for key in ("data_dir", "backup_dir", "charts_dir", "export_dir", "log_dir"):
            os.makedirs(FILE_PATHS[key], exist_ok=True)
        return True
    except OSError:
        return False
