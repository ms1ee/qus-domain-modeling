"""Global configuration constants for the library management system."""
import os
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parents[2]
DATA_DIR = PROJECT_ROOT / "data"
LOG_DIR = PROJECT_ROOT / "logs"

FILE_PATHS = {
    "project_root": str(PROJECT_ROOT),
    "data_dir": str(DATA_DIR),
    "charts_dir": str(DATA_DIR / "charts"),
    "backup_dir": str(DATA_DIR / "backup"),
    "export_dir": str(DATA_DIR / "export"),
    "database_file": str(DATA_DIR / "library.db"),
    "sample_data": str(DATA_DIR / "sample_data.json"),
    "log_dir": str(LOG_DIR),
    "log_file": str(LOG_DIR / "system.log"),
}

LOAN_PERIOD_DAYS = 30
MAX_BORROW_LIMIT = 5
RESERVATION_LIMIT = 5
LOW_STOCK_THRESHOLD = 3
BACKUP_INTERVAL_HOURS = 24
DEFAULT_ADMIN_ID = "admin"
DEFAULT_ADMIN_PASSWORD = "admin123"
DATE_FORMAT = "%Y-%m-%d"


def ensure_output_dirs():
    """Create the data, chart, backup, export and log directories if missing."""
    for key in ("data_dir", "charts_dir", "backup_dir", "export_dir", "log_dir"):
        try:
            os.makedirs(FILE_PATHS[key], exist_ok=True)
        except OSError:
            pass
