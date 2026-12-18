"""Application-wide configuration settings and directory helpers."""
import os

BASE_DIR = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
DATA_DIR = os.path.join(BASE_DIR, "data")
LOG_DIR = os.path.join(BASE_DIR, "logs")
CHARTS_DIR = os.path.join(DATA_DIR, "charts")
BACKUP_DIR = os.path.join(DATA_DIR, "backup")
EXPORT_DIR = os.path.join(DATA_DIR, "export")

FILE_PATHS = {
    "base_dir": BASE_DIR,
    "data_dir": DATA_DIR,
    "log_dir": LOG_DIR,
    "log_file": os.path.join(LOG_DIR, "system.log"),
    "charts_dir": CHARTS_DIR,
    "backup_dir": BACKUP_DIR,
    "export_dir": EXPORT_DIR,
    "db_file": os.path.join(DATA_DIR, "library.db"),
    "sample_data": os.path.join(DATA_DIR, "sample_data.json"),
}

APP_NAME = "Library Management System"
LOAN_PERIOD_DAYS = 30
MAX_BORROW_LIMIT = 10
LOW_STOCK_THRESHOLD = 3
BACKUP_INTERVAL_HOURS = 24
CHART_RETENTION_DAYS = 30
DB_POOL_SIZE = 5
DATE_FORMAT = "%Y-%m-%d"


def ensure_directories():
    """Create the data, log, chart, backup and export directories if needed."""
    for key in ("data_dir", "log_dir", "charts_dir", "backup_dir", "export_dir"):
        os.makedirs(FILE_PATHS[key], exist_ok=True)
