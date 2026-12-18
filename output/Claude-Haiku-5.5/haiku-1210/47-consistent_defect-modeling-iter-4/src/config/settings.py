"""Application-wide configuration settings and directory helpers."""
import os

PROJECT_ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
_DATA_DIR = os.path.join(PROJECT_ROOT, "data")
_LOG_DIR = os.path.join(PROJECT_ROOT, "logs")

FILE_PATHS = {
    "project_root": PROJECT_ROOT,
    "data_dir": _DATA_DIR,
    "database_file": os.path.join(_DATA_DIR, "library.db"),
    "backup_dir": os.path.join(_DATA_DIR, "backup"),
    "charts_dir": os.path.join(_DATA_DIR, "images"),
    "export_dir": os.path.join(_DATA_DIR, "export"),
    "log_dir": _LOG_DIR,
    "operation_log": os.path.join(_LOG_DIR, "operation.log"),
    "system_log": os.path.join(_LOG_DIR, "system.log"),
}

DB_SETTINGS = {
    "mode": "sqlite",
    "pool_size": 5,
    "timeout": 10.0,
}

BUSINESS_RULES = {
    "max_borrow_regular": 5,
    "max_borrow_admin": 10,
    "max_copies_per_user": 2,
    "loan_period_days": 30,
    "low_stock_threshold": 5,
    "backup_interval_seconds": 86400,
}


def ensure_directories():
    """Create all output directories used by the application."""
    for key in ("data_dir", "backup_dir", "charts_dir", "export_dir", "log_dir"):
        os.makedirs(FILE_PATHS[key], exist_ok=True)
