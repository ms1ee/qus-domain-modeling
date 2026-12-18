"""Central configuration values and directory helpers."""
import os

PROJECT_ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), os.pardir, os.pardir))
DATA_DIR = os.path.join(PROJECT_ROOT, "data")
LOG_DIR = os.path.join(PROJECT_ROOT, "logs")

FILE_PATHS = {
    "project_root": PROJECT_ROOT,
    "data_dir": DATA_DIR,
    "charts_dir": os.path.join(DATA_DIR, "charts"),
    "backup_dir": os.path.join(DATA_DIR, "backup"),
    "export_dir": os.path.join(DATA_DIR, "export"),
    "log_dir": LOG_DIR,
    "log_file": os.path.join(LOG_DIR, "system.log"),
}

# Database configuration (SQLite is the active mode in this build)
SQLITE_DB_PATH = os.path.join(DATA_DIR, "library.db")
DB_POOL_SIZE = 5

# Circulation business rules
REGULAR_BORROW_LIMIT = 5
ADMIN_BORROW_LIMIT = 10
LOAN_PERIOD_DAYS = 30
LOW_STOCK_THRESHOLD = 3

# Maintenance
AUTO_BACKUP_INTERVAL_HOURS = 24
CHART_RETENTION_DAYS = 7


def ensure_directories():
    """Create the data, backup, chart, export and log directories if they are missing."""
    for key in ("data_dir", "charts_dir", "backup_dir", "export_dir", "log_dir"):
        os.makedirs(FILE_PATHS[key], exist_ok=True)
