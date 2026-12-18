"""Project-wide configuration: file locations, business rules and limits."""
import os

PROJECT_ROOT = os.path.abspath(os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", ".."))
DATA_DIR = os.path.join(PROJECT_ROOT, "data")
CHARTS_DIR = os.path.join(DATA_DIR, "charts")
BACKUP_DIR = os.path.join(DATA_DIR, "backup")
EXPORT_DIR = os.path.join(DATA_DIR, "export")
LOG_DIR = os.path.join(PROJECT_ROOT, "logs")
LOG_FILE = os.path.join(LOG_DIR, "system.log")
DB_FILE = os.path.join(DATA_DIR, "library.db")

FILE_PATHS = {
    "project_root": PROJECT_ROOT,
    "data_dir": DATA_DIR,
    "charts_dir": CHARTS_DIR,
    "backup_dir": BACKUP_DIR,
    "export_dir": EXPORT_DIR,
    "log_dir": LOG_DIR,
    "log_file": LOG_FILE,
    "db_file": DB_FILE,
}

DIRECTORIES = (DATA_DIR, CHARTS_DIR, BACKUP_DIR, EXPORT_DIR, LOG_DIR)

BORROW_LIMIT_USER = 5
BORROW_LIMIT_ADMIN = 10
LOAN_PERIOD_DAYS = 30
LOW_STOCK_THRESHOLD = 3
BACKUP_INTERVAL_SECONDS = 24 * 60 * 60
CHART_RETENTION_DAYS = 30

STUDENT_ID_MIN_LENGTH = 4
STUDENT_ID_MAX_LENGTH = 10
PASSWORD_MIN_LENGTH = 6
PASSWORD_MAX_LENGTH = 20
MAX_STOCK = 100000


def ensure_directories() -> bool:
    """Create the data, backup, export, chart and log directories if missing."""
    ok = True
    for directory in DIRECTORIES:
        try:
            os.makedirs(directory, exist_ok=True)
        except OSError as exc:
            ok = False
            print(f"Warning: cannot create directory {directory}: {exc.strerror or exc}")
    return ok
