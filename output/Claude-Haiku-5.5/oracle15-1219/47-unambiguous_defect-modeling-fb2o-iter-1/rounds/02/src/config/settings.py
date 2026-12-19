"""Application-wide configuration constants and path helpers."""
import os

APP_NAME = "Library Management System"
APP_VERSION = "1.0.0"

PROJECT_ROOT = os.path.abspath(
    os.path.join(os.path.dirname(os.path.abspath(__file__)), os.pardir, os.pardir)
)
DATA_DIR = os.path.join(PROJECT_ROOT, "data")
LOG_DIR = os.path.join(PROJECT_ROOT, "logs")

FILE_PATHS = {
    "project_root": PROJECT_ROOT,
    "data_dir": DATA_DIR,
    "db_file": os.path.join(DATA_DIR, "library.db"),
    "backup_dir": os.path.join(DATA_DIR, "backup"),
    "chart_dir": os.path.join(DATA_DIR, "charts"),
    "export_dir": os.path.join(DATA_DIR, "export"),
    "log_dir": LOG_DIR,
    "log_file": os.path.join(LOG_DIR, "system.log"),
}

DATABASE_CONFIG = {
    "mode": "sqlite",
    "db_file": FILE_PATHS["db_file"],
    "pool_size": 5,
    "timeout": 10.0,
}

LOAN_LIMITS = {"user": 5, "admin": 10}
LOAN_PERIOD_DAYS = 30
LOW_STOCK_THRESHOLD = 3
AUTO_BACKUP_INTERVAL_HOURS = 24
CHART_RETENTION_DAYS = 7
DEFAULT_IMPORT_PASSWORD = "ChangeMe123"

DEFAULT_ADMIN = {
    "student_id": "admin",
    "name": "System Administrator",
    "password": "Admin123",
}


def ensure_directories():
    """Create all output directories. Returns False if a directory cannot be created."""
    ok = True
    for key in ("data_dir", "backup_dir", "chart_dir", "export_dir", "log_dir"):
        try:
            os.makedirs(FILE_PATHS[key], exist_ok=True)
        except OSError as exc:
            ok = False
            print(f"Warning: could not create directory {FILE_PATHS[key]}: {exc}")
    return ok
