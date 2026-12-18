"""Global configuration settings for the library management system."""

import os

BASE_DIR = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
SRC_DIR = os.path.join(BASE_DIR, "src")
DATA_DIR = os.path.join(BASE_DIR, "data")
CHARTS_DIR = os.path.join(DATA_DIR, "charts")
BACKUP_DIR = os.path.join(DATA_DIR, "backup")
EXPORT_DIR = os.path.join(DATA_DIR, "export")
LOG_DIR = os.path.join(BASE_DIR, "logs")
DATABASE_FILE = os.path.join(DATA_DIR, "library.db")

FILE_PATHS = {
    "base_dir": BASE_DIR,
    "data_dir": DATA_DIR,
    "charts_dir": CHARTS_DIR,
    "backup_dir": BACKUP_DIR,
    "export_dir": EXPORT_DIR,
    "log_dir": LOG_DIR,
    "log_file": os.path.join(LOG_DIR, "system.log"),
    "database_file": DATABASE_FILE,
    "sample_data": os.path.join(DATA_DIR, "sample_data.json"),
}

# Borrowing limits (number of books on loan at the same time)
BORROW_LIMITS = {"user": 5, "admin": 10}
LOAN_PERIOD_DAYS = 30
LOW_STOCK_THRESHOLD = 3
AUTO_BACKUP_INTERVAL_HOURS = 24
CHART_RETENTION_DAYS = 7

DB_POOL_SIZE = 5
DB_TIMEOUT_SECONDS = 10

# Matches the StudentId column definition VARCHAR(20) in the user table.
STUDENT_ID_MIN_LENGTH = 4
STUDENT_ID_MAX_LENGTH = 20
PASSWORD_MIN_LENGTH = 6
PASSWORD_MAX_LENGTH = 32
MAX_STOCK_QUANTITY = 100000

DEFAULT_ADMIN_ID = "admin"
DEFAULT_ADMIN_PASSWORD = "Admin123"
