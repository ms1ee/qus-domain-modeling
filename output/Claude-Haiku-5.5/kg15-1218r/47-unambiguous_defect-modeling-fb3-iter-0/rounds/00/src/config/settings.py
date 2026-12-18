"""Global configuration for the Library Management System."""

import os

# The project root is the parent directory of src/.
BASE_DIR = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
DATA_DIR = os.path.join(BASE_DIR, "data")
LOG_DIR = os.path.join(BASE_DIR, "logs")

FILE_PATHS = {
    "base_dir": BASE_DIR,
    "data_dir": DATA_DIR,
    "db_file": os.path.join(DATA_DIR, "library.db"),
    "charts_dir": os.path.join(DATA_DIR, "charts"),
    "backup_dir": os.path.join(DATA_DIR, "backup"),
    "export_dir": os.path.join(DATA_DIR, "export"),
    "log_dir": LOG_DIR,
    "log_file": os.path.join(LOG_DIR, "system.log"),
    "sample_data": os.path.join(DATA_DIR, "sample_data.json"),
}

APP_NAME = "Library Management System"
APP_VERSION = "1.0.0"

LOAN_PERIOD_DAYS = 30
USER_BORROW_LIMIT = 5
ADMIN_BORROW_LIMIT = 10
LOW_STOCK_THRESHOLD = 3
AUTO_BACKUP_INTERVAL_HOURS = 24
CHART_RETENTION_DAYS = 30

DEFAULT_ADMIN_ID = "admin"
DEFAULT_ADMIN_PASSWORD = "Admin123"
DEFAULT_ADMIN_NAME = "Administrator"
