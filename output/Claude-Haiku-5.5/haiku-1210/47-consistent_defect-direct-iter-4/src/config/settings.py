"""Global configuration for the Library Management System."""
import os

SRC_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
BASE_DIR = os.path.dirname(SRC_DIR)

DATA_DIR = os.path.join(BASE_DIR, "data")
LOG_DIR = os.path.join(BASE_DIR, "logs")

DATABASE_FILE = os.path.join(DATA_DIR, "library.db")

FILE_PATHS = {
    "base_dir": BASE_DIR,
    "data_dir": DATA_DIR,
    "db_file": DATABASE_FILE,
    "backup_dir": os.path.join(DATA_DIR, "backup"),
    "chart_dir": os.path.join(DATA_DIR, "images"),
    "export_dir": os.path.join(DATA_DIR, "export"),
    "log_dir": LOG_DIR,
    "system_log": os.path.join(LOG_DIR, "system.log"),
    "operation_log": os.path.join(LOG_DIR, "operation.log"),
}

# Circulation rules
MAX_BORROW_REGULAR = 5          # regular users: maximum books held at once
MAX_BORROW_ADMIN = 10           # administrators: maximum books held at once
MAX_COPIES_PER_USER = 2         # maximum copies of the same title per user
LOAN_PERIOD_DAYS = 30           # default loan period

# Inventory / statistics
LOW_STOCK_THRESHOLD = 5         # books with fewer copies are reported as low stock

# Backup and database
BACKUP_INTERVAL_HOURS = 24
DB_CONNECT_TIMEOUT = 10


def ensure_directories():
    """Create the output directories used by the system."""
    for key in ("data_dir", "backup_dir", "chart_dir", "export_dir", "log_dir"):
        os.makedirs(FILE_PATHS[key], exist_ok=True)
