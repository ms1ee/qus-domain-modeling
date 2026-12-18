"""Application-wide configuration settings and output directory setup."""
import os

PROJECT_ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

DATA_DIR = os.path.join(PROJECT_ROOT, "data")
CHART_DIR = os.path.join(DATA_DIR, "charts")
BACKUP_DIR = os.path.join(DATA_DIR, "backup")
EXPORT_DIR = os.path.join(DATA_DIR, "export")
LOG_DIR = os.path.join(PROJECT_ROOT, "logs")
DB_PATH = os.path.join(DATA_DIR, "library.db")
LOG_FILE = os.path.join(LOG_DIR, "system.log")

FILE_PATHS = {
    "project_root": PROJECT_ROOT,
    "data_dir": DATA_DIR,
    "chart_dir": CHART_DIR,
    "backup_dir": BACKUP_DIR,
    "export_dir": EXPORT_DIR,
    "log_dir": LOG_DIR,
    "log_file": LOG_FILE,
    "db_path": DB_PATH,
}

APP_NAME = "Library Management System"

MAX_BORROW_LIMIT_USER = 5
MAX_BORROW_LIMIT_ADMIN = 10
LOAN_PERIOD_DAYS = 30
LOW_STOCK_THRESHOLD = 3
BACKUP_INTERVAL_HOURS = 24
DB_POOL_SIZE = 5
DB_TIMEOUT_SECONDS = 10
MAX_INPUT_LENGTH = 200

DEFAULT_ADMIN_ID = "admin"
DEFAULT_ADMIN_PASSWORD = "admin123"


def ensure_directories() -> bool:
    """Create the output directories (data, charts, backup, export, logs)."""
    ok = True
    for key in ("data_dir", "chart_dir", "backup_dir", "export_dir", "log_dir"):
        try:
            os.makedirs(FILE_PATHS[key], exist_ok=True)
        except OSError as exc:
            ok = False
            print(f"Warning: cannot create directory {FILE_PATHS[key]}: {exc}")
    return ok


ensure_directories()
