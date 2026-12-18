"""Global configuration for the Library Management System."""

import os
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parents[2]
DATA_DIR = PROJECT_ROOT / "data"
LOG_DIR = PROJECT_ROOT / "logs"

FILE_PATHS = {
    "project_root": str(PROJECT_ROOT),
    "data_dir": str(DATA_DIR),
    "db_file": str(DATA_DIR / "library.db"),
    "charts_dir": str(DATA_DIR / "charts"),
    "backup_dir": str(DATA_DIR / "backup"),
    "export_dir": str(DATA_DIR / "export"),
    "log_dir": str(LOG_DIR),
    "log_file": str(LOG_DIR / "system.log"),
}

BUSINESS_CONFIG = {
    "max_borrow_limit": 3,
    "loan_period_days": 30,
    "low_stock_threshold": 3,
    "backup_interval_seconds": 24 * 60 * 60,
    "backup_keep_count": 10,
    "db_pool_size": 5,
    "db_busy_timeout_seconds": 10,
}

APP_NAME = "Library Management System"
APP_VERSION = "1.0.0"


def ensure_directories():
    """Create output directories (data, charts, backup, export, logs) if missing."""
    for key in ("data_dir", "charts_dir", "backup_dir", "export_dir", "log_dir"):
        try:
            os.makedirs(FILE_PATHS[key], exist_ok=True)
        except OSError:
            # Directory problems are reported when the feature is used.
            pass


ensure_directories()
