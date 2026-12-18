"""Central configuration: paths, business rules and database settings."""
import os

PROJECT_ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
DATA_DIR = os.path.join(PROJECT_ROOT, "data")
LOG_DIR = os.path.join(PROJECT_ROOT, "logs")

FILE_PATHS = {
    "root": PROJECT_ROOT,
    "data_dir": DATA_DIR,
    "db_file": os.path.join(DATA_DIR, "library.db"),
    "charts_dir": os.path.join(DATA_DIR, "charts"),
    "backup_dir": os.path.join(DATA_DIR, "backup"),
    "export_dir": os.path.join(DATA_DIR, "export"),
    "log_dir": LOG_DIR,
}
LOG_FILE = os.path.join(LOG_DIR, "system.log")

LOAN_PERIOD_DAYS = 30
USER_BORROW_LIMIT = 5
ADMIN_BORROW_LIMIT = 10
LOW_STOCK_THRESHOLD = 3
POOL_SIZE = 5
AUTO_BACKUP_INTERVAL_HOURS = 24
CHART_RETENTION_DAYS = 7
DEFAULT_ADMIN_ID = "admin"
DEFAULT_ADMIN_PASSWORD = "admin123"


def ensure_directories():
    """Create all output directories (data, charts, backup, export, logs)."""
    for key in ("data_dir", "charts_dir", "backup_dir", "export_dir", "log_dir"):
        os.makedirs(FILE_PATHS[key], exist_ok=True)
