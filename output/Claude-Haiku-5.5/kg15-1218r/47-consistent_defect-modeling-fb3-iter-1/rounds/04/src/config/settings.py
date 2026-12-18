"""Global settings and file-system locations for the library management system."""
import os

SRC_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
ROOT_DIR = os.path.dirname(SRC_DIR)

FILE_PATHS = {
    "root_dir": ROOT_DIR,
    "data_dir": os.path.join(ROOT_DIR, "data"),
    "db_file": os.path.join(ROOT_DIR, "data", "library.db"),
    "backup_dir": os.path.join(ROOT_DIR, "data", "backup"),
    "charts_dir": os.path.join(ROOT_DIR, "data", "charts"),
    "export_dir": os.path.join(ROOT_DIR, "data", "export"),
    "log_dir": os.path.join(ROOT_DIR, "logs"),
    "operation_log": os.path.join(ROOT_DIR, "logs", "operation.log"),
    "system_log": os.path.join(ROOT_DIR, "logs", "system.log"),
}

DB_POOL_SIZE = 5
DB_TIMEOUT_SECONDS = 10
LOAN_PERIOD_DAYS = 30
MAX_BORROW_USER = 5
MAX_BORROW_ADMIN = 10
MAX_COPIES_PER_BOOK = 2
LOW_STOCK_THRESHOLD = 5
BACKUP_INTERVAL_HOURS = 24
CHART_RETENTION_DAYS = 7


def ensure_directories() -> None:
    """Create data, backup, chart, export and log directories if they are missing."""
    for key in ("data_dir", "backup_dir", "charts_dir", "export_dir", "log_dir"):
        try:
            os.makedirs(FILE_PATHS[key], exist_ok=True)
        except OSError:
            pass
