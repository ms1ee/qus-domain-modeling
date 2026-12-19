"""Global configuration: file locations, business limits and tunables."""
import os

PROJECT_ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", ".."))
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
    "operation_log": os.path.join(LOG_DIR, "operation.log"),
    "system_log": os.path.join(LOG_DIR, "system.log"),
}

# Maximum number of books currently on loan per borrower type.
BORROW_LIMITS = {"user": 5, "admin": 10}
# A user may hold at most this many copies of the same book (one record per user and book).
MAX_COPIES_PER_USER = 1
# Loan period in days (configurable).
LOAN_PERIOD_DAYS = 30
# Books with stock below this value are reported as insufficient stock.
LOW_STOCK_THRESHOLD = 5
# Automatic backup interval (daily).
BACKUP_INTERVAL_SECONDS = 24 * 60 * 60
# Number of pooled SQLite connections.
POOL_SIZE = 5
