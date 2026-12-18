"""Global configuration for the Library Management System."""
import os

BASE_DIR = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

FILE_PATHS = {
    "base_dir": BASE_DIR,
    "data_dir": os.path.join(BASE_DIR, "data"),
    "db_file": os.path.join(BASE_DIR, "data", "library.db"),
    "backup_dir": os.path.join(BASE_DIR, "data", "backup"),
    "charts_dir": os.path.join(BASE_DIR, "data", "charts"),
    "export_dir": os.path.join(BASE_DIR, "data", "exports"),
    "log_dir": os.path.join(BASE_DIR, "logs"),
    "log_file": os.path.join(BASE_DIR, "logs", "system.log"),
}

DB_POOL_SIZE = 5
BORROW_LIMITS = {"user": 5, "admin": 10}
LOAN_PERIOD_DAYS = 30
LOW_STOCK_THRESHOLD = 3
AUTO_BACKUP_INTERVAL_HOURS = 24

DEFAULT_ADMIN_ID = "admin"
DEFAULT_ADMIN_NAME = "Administrator"
DEFAULT_ADMIN_PASSWORD = "admin123"

MIN_PASSWORD_LENGTH = 6
MAX_PASSWORD_LENGTH = 32


def ensure_directories() -> None:
    """Create the output directories (data, backup, charts, exports, logs) if missing."""
    for key in ("data_dir", "backup_dir", "charts_dir", "export_dir", "log_dir"):
        try:
            os.makedirs(FILE_PATHS[key], exist_ok=True)
        except OSError:
            # Failures are reported later by the component that needs the directory.
            pass
