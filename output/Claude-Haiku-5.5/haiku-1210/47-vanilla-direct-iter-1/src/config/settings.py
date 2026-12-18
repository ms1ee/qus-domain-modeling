"""Global settings: file locations, business limits and application metadata."""
import os

SRC_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
PROJECT_ROOT = os.path.dirname(SRC_DIR)
DATA_DIR = os.path.join(PROJECT_ROOT, "data")
LOG_DIR = os.path.join(PROJECT_ROOT, "logs")

FILE_PATHS = {
    "project_root": PROJECT_ROOT,
    "data_dir": DATA_DIR,
    "log_dir": LOG_DIR,
    "log_file": os.path.join(LOG_DIR, "system.log"),
    "charts_dir": os.path.join(DATA_DIR, "charts"),
    "backup_dir": os.path.join(DATA_DIR, "backup"),
    "export_dir": os.path.join(DATA_DIR, "export"),
}

# Circulation rules
LOAN_PERIOD_DAYS = 30
MAX_BORROW_USER = 5
MAX_BORROW_ADMIN = 10
LOW_STOCK_THRESHOLD = 3

# Maintenance
BACKUP_INTERVAL_SECONDS = 24 * 60 * 60
CHART_RETENTION_DAYS = 7

# Initial administrator account created on first start
DEFAULT_ADMIN_ID = "admin"
DEFAULT_ADMIN_PASSWORD = "admin123"

APP_NAME = "Library Management System"
APP_VERSION = "1.0.0"

for _key in ("data_dir", "log_dir", "charts_dir", "backup_dir", "export_dir"):
    try:
        os.makedirs(FILE_PATHS[_key], exist_ok=True)
    except OSError:
        pass
