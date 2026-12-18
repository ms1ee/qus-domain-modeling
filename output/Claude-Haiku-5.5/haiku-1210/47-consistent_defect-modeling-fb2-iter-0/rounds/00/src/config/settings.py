"""Application-wide settings: file locations and business rule constants."""
import os

SRC_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
PROJECT_ROOT = os.path.dirname(SRC_DIR)
DATA_DIR = os.path.join(PROJECT_ROOT, "data")
LOG_DIR = os.path.join(PROJECT_ROOT, "logs")

FILE_PATHS = {
    "project_root": PROJECT_ROOT,
    "data_dir": DATA_DIR,
    "database": os.path.join(DATA_DIR, "library.db"),
    "backup_dir": os.path.join(DATA_DIR, "backup"),
    "chart_dir": os.path.join(DATA_DIR, "charts"),
    "export_dir": os.path.join(DATA_DIR, "export"),
    "log_dir": LOG_DIR,
    "operation_log": os.path.join(LOG_DIR, "operation.log"),
    "system_log": os.path.join(LOG_DIR, "system.log"),
}

BUSINESS_RULES = {
    "max_borrow_regular": 5,
    "max_borrow_admin": 10,
    "max_copies_per_user": 2,
    "loan_period_days": 30,
    "low_stock_threshold": 5,
    "reservation_queue_limit": 5,
    "auto_backup_interval_seconds": 24 * 60 * 60,
    "connection_pool_size": 5,
}


def ensure_directories():
    """Create the output directories used by the application."""
    for key in ("data_dir", "backup_dir", "chart_dir", "export_dir", "log_dir"):
        os.makedirs(FILE_PATHS[key], exist_ok=True)
