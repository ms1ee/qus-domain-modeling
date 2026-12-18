"""Global configuration settings for the Library Management System."""
import os

PROJECT_ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
DATA_DIR = os.path.join(PROJECT_ROOT, "data")
LOG_DIR = os.path.join(PROJECT_ROOT, "logs")

FILE_PATHS = {
    "project_root": PROJECT_ROOT,
    "data_dir": DATA_DIR,
    "db_file": os.path.join(DATA_DIR, "library.db"),
    "charts_dir": os.path.join(DATA_DIR, "charts"),
    "backup_dir": os.path.join(DATA_DIR, "backup"),
    "export_dir": os.path.join(DATA_DIR, "export"),
    "log_dir": LOG_DIR,
    "log_file": os.path.join(LOG_DIR, "system.log"),
}

DATABASE_CONFIG = {
    "mode": "sqlite",
    "db_file": FILE_PATHS["db_file"],
    "pool_size": 5,
    "timeout": 10,
}

BUSINESS_RULES = {
    "max_borrow_regular": 5,
    "max_borrow_admin": 10,
    "loan_period_days": 30,
    "low_stock_threshold": 3,
}

BACKUP_INTERVAL_SECONDS = 24 * 60 * 60
CHART_RETENTION_DAYS = 30

# Account created automatically when no administrator exists.
DEFAULT_ADMIN = {
    "student_id": "admin",
    "name": "Administrator",
    "password": "admin123",
}


def ensure_directories():
    """Create output directories used by the system (data, charts, backup, logs)."""
    for key in ("data_dir", "charts_dir", "backup_dir", "export_dir", "log_dir"):
        try:
            os.makedirs(FILE_PATHS[key], exist_ok=True)
        except OSError:
            pass


ensure_directories()
