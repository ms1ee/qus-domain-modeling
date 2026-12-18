"""Global configuration constants and file locations."""

import os

PROJECT_ROOT = os.path.abspath(
    os.path.join(os.path.dirname(os.path.abspath(__file__)), os.pardir, os.pardir)
)
DATA_DIR = os.path.join(PROJECT_ROOT, "data")
LOG_DIR = os.path.join(PROJECT_ROOT, "logs")

FILE_PATHS = {
    "project_root": PROJECT_ROOT,
    "data_dir": DATA_DIR,
    "db_file": os.path.join(DATA_DIR, "library.db"),
    "charts_dir": os.path.join(DATA_DIR, "charts"),
    "backup_dir": os.path.join(DATA_DIR, "backup"),
    "export_dir": os.path.join(DATA_DIR, "export"),
    "log_dir": LOG_DIR,
    "log_file": os.path.join(LOG_DIR, "system.log"),
}

# Database settings
DB_TIMEOUT_SECONDS = 10
POOL_SIZE = 5

# Business constants
MAX_BORROW_REGULAR = 5
MAX_BORROW_ADMIN = 10
LOAN_PERIOD_DAYS = 30
LOW_STOCK_THRESHOLD = 3

# Maintenance constants
AUTO_BACKUP_INTERVAL_HOURS = 24
CHART_RETENTION_DAYS = 7
