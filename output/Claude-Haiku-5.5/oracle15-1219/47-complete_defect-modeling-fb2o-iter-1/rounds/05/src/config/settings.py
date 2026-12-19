"""Global settings and file locations for the library management system."""
import os

PROJECT_ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
DATA_DIR = os.path.join(PROJECT_ROOT, "data")

FILE_PATHS = {
    "project_root": PROJECT_ROOT,
    "data_dir": DATA_DIR,
    "db_file": os.path.join(DATA_DIR, "library.db"),
    "charts_dir": os.path.join(DATA_DIR, "charts"),
    "backup_dir": os.path.join(DATA_DIR, "backup"),
    "export_dir": os.path.join(DATA_DIR, "export"),
    "log_dir": os.path.join(PROJECT_ROOT, "logs"),
    "log_file": os.path.join(PROJECT_ROOT, "logs", "system.log"),
}

APP_NAME = "Library Management System"
APP_VERSION = "1.0.0"

LOAN_PERIOD_DAYS = 30
MAX_BORROW_LIMIT = 10
LOW_STOCK_THRESHOLD = 3
BACKUP_INTERVAL_SECONDS = 24 * 60 * 60

DEFAULT_ADMIN = {
    "student_id": "admin",
    "name": "Administrator",
    "password": "admin123",
    "tel": None,
}


def ensure_directories() -> bool:
    """Create the output directories (data, charts, backup, export, logs)."""
    try:
        for key in ("data_dir", "charts_dir", "backup_dir", "export_dir", "log_dir"):
            os.makedirs(FILE_PATHS[key], exist_ok=True)
        return True
    except OSError as exc:
        print(f"[WARNING] Could not create output directories: {exc}")
        return False
