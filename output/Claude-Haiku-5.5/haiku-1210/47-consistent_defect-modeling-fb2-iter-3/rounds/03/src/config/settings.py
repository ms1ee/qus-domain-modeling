"""Global configuration for the Library Management System."""
import os

PROJECT_ROOT = os.path.abspath(
    os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "..")
)
DATA_DIR = os.path.join(PROJECT_ROOT, "data")
LOG_DIR = os.path.join(PROJECT_ROOT, "logs")

FILE_PATHS = {
    "project_root": PROJECT_ROOT,
    "data_dir": DATA_DIR,
    "backup_dir": os.path.join(DATA_DIR, "backup"),
    "chart_dir": os.path.join(DATA_DIR, "charts"),
    "export_dir": os.path.join(DATA_DIR, "export"),
    "log_dir": LOG_DIR,
    "operation_log": os.path.join(LOG_DIR, "operation.log"),
    "system_log": os.path.join(LOG_DIR, "system.log"),
    "database": os.path.join(DATA_DIR, "library.db"),
}

DATABASE_PATH = FILE_PATHS["database"]
DB_POOL_SIZE = 5
DB_TIMEOUT_SECONDS = 10

# Circulation rules
BORROW_LIMIT_USER = 5          # regular users: maximum simultaneous loans
BORROW_LIMIT_ADMIN = 10        # administrators: maximum simultaneous loans
MAX_COPIES_PER_BOOK_PER_USER = 2
LOAN_PERIOD_DAYS = 30
MAX_RESERVATIONS_PER_BOOK = 10

# Inventory / statistics rules
LOW_STOCK_THRESHOLD = 5        # books with fewer copies are listed as low stock
BACKUP_INTERVAL_HOURS = 24
BACKUP_KEEP_COUNT = 30

# Default administrator seeded on first start-up (change the password after first login)
DEFAULT_ADMIN_ID = "admin"
DEFAULT_ADMIN_PASSWORD = "admin123"
