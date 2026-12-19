"""Central configuration for the library management system."""
from pathlib import Path

BASE_DIR = Path(__file__).resolve().parents[2]
DATA_DIR = BASE_DIR / "data"
CHARTS_DIR = DATA_DIR / "charts"
BACKUP_DIR = DATA_DIR / "backup"
EXPORT_DIR = DATA_DIR / "export"
LOG_DIR = BASE_DIR / "logs"

FILE_PATHS = {
    "base_dir": str(BASE_DIR),
    "data_dir": str(DATA_DIR),
    "charts_dir": str(CHARTS_DIR),
    "backup_dir": str(BACKUP_DIR),
    "export_dir": str(EXPORT_DIR),
    "log_dir": str(LOG_DIR),
    "log_file": str(LOG_DIR / "system.log"),
    "db_file": str(DATA_DIR / "library.db"),
}

APP_NAME = "Library Management System"
APP_VERSION = "1.0.0"

DB_PATH = FILE_PATHS["db_file"]
DB_POOL_SIZE = 5
DB_TIMEOUT_SECONDS = 10

BORROW_LIMIT_USER = 5
BORROW_LIMIT_ADMIN = 10
LOAN_PERIOD_DAYS = 30
RESERVATION_CAP = 10
LOW_STOCK_THRESHOLD = 3

PASSWORD_MIN_LENGTH = 6
PASSWORD_MAX_LENGTH = 20

AUTO_BACKUP_INTERVAL_SECONDS = 24 * 60 * 60


def ensure_directories():
    """Create the data, backup, export, chart and log directories if needed."""
    for key in ("data_dir", "charts_dir", "backup_dir", "export_dir", "log_dir"):
        try:
            Path(FILE_PATHS[key]).mkdir(parents=True, exist_ok=True)
        except OSError as exc:
            print(f"Warning: cannot create directory {FILE_PATHS[key]}: {exc}")
