"""Global configuration for the Library Management System."""
import os

SRC_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
PROJECT_ROOT = os.path.dirname(SRC_DIR)

FILE_PATHS = {
    "project_root": PROJECT_ROOT,
    "data_dir": os.path.join(PROJECT_ROOT, "data"),
    "backup_dir": os.path.join(PROJECT_ROOT, "data", "backup"),
    "chart_dir": os.path.join(PROJECT_ROOT, "data", "charts"),
    "export_dir": os.path.join(PROJECT_ROOT, "data", "export"),
    "log_dir": os.path.join(PROJECT_ROOT, "logs"),
    "sqlite_db": os.path.join(PROJECT_ROOT, "data", "library.db"),
}

DATABASE_CONFIG = {
    "mode": "sqlite",
    "pool_size": 5,
    "busy_timeout_seconds": 5.0,
}

BORROW_LIMITS = {"user": 5, "admin": 10}
MAX_COPIES_PER_USER_PER_BOOK = 2
LOAN_PERIOD_DAYS = 30
LOW_STOCK_THRESHOLD = 5
MAX_BACKUPS_KEPT = 30
BACKUP_INTERVAL_SECONDS = 24 * 60 * 60
PASSWORD_MIN_LENGTH = 6
PASSWORD_MAX_LENGTH = 40

# Created on first initialization when no administrator exists.
DEFAULT_ADMIN = {"student_id": "admin", "name": "Administrator", "password": "admin123"}


def ensure_directories():
    """Create the output directories used by the system."""
    for key in ("data_dir", "backup_dir", "chart_dir", "export_dir", "log_dir"):
        try:
            os.makedirs(FILE_PATHS[key], exist_ok=True)
        except OSError as exc:
            print(f"[WARNING] Could not create directory {FILE_PATHS[key]}: {exc}")
