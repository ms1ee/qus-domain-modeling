"""Global configuration for the Library Management System."""
import os

PROJECT_ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
DATA_DIR = os.path.join(PROJECT_ROOT, "data")
CHARTS_DIR = os.path.join(DATA_DIR, "charts")
BACKUP_DIR = os.path.join(DATA_DIR, "backup")
EXPORT_DIR = os.path.join(DATA_DIR, "export")
LOG_DIR = os.path.join(PROJECT_ROOT, "logs")
DEFAULT_DB_PATH = os.path.join(DATA_DIR, "library.db")

FILE_PATHS = {
    "project_root": PROJECT_ROOT,
    "data_dir": DATA_DIR,
    "charts_dir": CHARTS_DIR,
    "backup_dir": BACKUP_DIR,
    "export_dir": EXPORT_DIR,
    "log_dir": LOG_DIR,
    "log_file": os.path.join(LOG_DIR, "system.log"),
    "db_path": DEFAULT_DB_PATH,
}

# Borrowing limits (maximum simultaneous active loans)
BORROW_LIMITS = {"user": 5, "admin": 10}
LOAN_PERIOD_DAYS = 30
LOW_STOCK_THRESHOLD = 3
BACKUP_INTERVAL_HOURS = 24
DB_TIMEOUT_SECONDS = 10
POOL_MAX_CONNECTIONS = 5


def ensure_directories():
    """Create all output directories used by the system."""
    for path in (DATA_DIR, CHARTS_DIR, BACKUP_DIR, EXPORT_DIR, LOG_DIR):
        try:
            os.makedirs(path, exist_ok=True)
        except OSError as exc:
            print(f"Warning: could not create directory {path}: {exc}")
