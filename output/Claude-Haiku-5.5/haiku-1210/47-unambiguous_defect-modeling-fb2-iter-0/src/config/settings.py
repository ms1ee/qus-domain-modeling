"""Global configuration for the Library Management System."""
from pathlib import Path

BASE_DIR = Path(__file__).resolve().parents[2]
DATA_DIR = BASE_DIR / "data"
CHARTS_DIR = DATA_DIR / "charts"
BACKUP_DIR = DATA_DIR / "backup"
EXPORT_DIR = DATA_DIR / "export"
LOG_DIR = BASE_DIR / "logs"
LOG_FILE = LOG_DIR / "system.log"
DB_PATH = DATA_DIR / "library.db"

FILE_PATHS = {
    "base_dir": str(BASE_DIR),
    "data_dir": str(DATA_DIR),
    "charts_dir": str(CHARTS_DIR),
    "backup_dir": str(BACKUP_DIR),
    "export_dir": str(EXPORT_DIR),
    "log_dir": str(LOG_DIR),
    "log_file": str(LOG_FILE),
    "db_path": str(DB_PATH),
}

APP_NAME = "Library Management System"
APP_VERSION = "1.0.0"

LOAN_PERIOD_DAYS = 30
MAX_BORROW_REGULAR = 3
MAX_BORROW_ADMIN = 10
LOW_STOCK_THRESHOLD = 3
AUTO_BACKUP_INTERVAL_SECONDS = 24 * 60 * 60
CHART_RETENTION_DAYS = 7

DB_POOL_SIZE = 5
DB_TIMEOUT_SECONDS = 10

STUDENT_ID_MIN_LENGTH = 4
STUDENT_ID_MAX_LENGTH = 10
PASSWORD_MIN_LENGTH = 6
PASSWORD_MAX_LENGTH = 32

DEFAULT_ADMIN_ID = "admin"
DEFAULT_ADMIN_PASSWORD = "Admin123"
DEFAULT_ADMIN_NAME = "Administrator"


def ensure_directories() -> None:
    """Create the output directories if they do not exist."""
    for directory in (DATA_DIR, CHARTS_DIR, BACKUP_DIR, EXPORT_DIR, LOG_DIR):
        try:
            directory.mkdir(parents=True, exist_ok=True)
        except OSError:
            pass


ensure_directories()
