"""Application-wide configuration settings."""
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parents[2]
DATA_DIR = PROJECT_ROOT / "data"

FILE_PATHS = {
    "project_root": str(PROJECT_ROOT),
    "data_dir": str(DATA_DIR),
    "db_file": str(DATA_DIR / "library.db"),
    "charts_dir": str(DATA_DIR / "charts"),
    "backup_dir": str(DATA_DIR / "backup"),
    "export_dir": str(DATA_DIR / "export"),
    "log_dir": str(PROJECT_ROOT / "logs"),
}

DB_PATH = FILE_PATHS["db_file"]
DB_TIMEOUT_SECONDS = 10
POOL_SIZE = 5

LOAN_PERIOD_DAYS = 30
MAX_BORROW_LIMIT = 5
LOW_STOCK_THRESHOLD = 3

AUTO_BACKUP_INTERVAL_HOURS = 24
CHART_RETENTION_COUNT = 20

DEFAULT_ADMIN_ID = "admin"
DEFAULT_ADMIN_NAME = "Administrator"
DEFAULT_ADMIN_PASSWORD = "admin123"

DATE_FORMAT = "%Y-%m-%d"
