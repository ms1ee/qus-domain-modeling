"""Global configuration settings for the library management system."""
import os

PROJECT_ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
DATA_DIR = os.path.join(PROJECT_ROOT, "data")
LOGS_DIR = os.path.join(PROJECT_ROOT, "logs")

FILE_PATHS = {
    "project_root": PROJECT_ROOT,
    "data_dir": DATA_DIR,
    "db_file": os.path.join(DATA_DIR, "library.db"),
    "chart_dir": os.path.join(DATA_DIR, "charts"),
    "backup_dir": os.path.join(DATA_DIR, "backup"),
    "export_dir": os.path.join(DATA_DIR, "export"),
    "log_dir": LOGS_DIR,
    "log_file": os.path.join(LOGS_DIR, "system.log"),
}

BORROW_LIMIT = 5                 # maximum books a user may hold at once
LOAN_DAYS = 30                   # default loan period in days
LOW_STOCK_THRESHOLD = 3          # books with stock below this are flagged
BACKUP_INTERVAL_HOURS = 24       # automatic backup period
CHART_RETENTION_DAYS = 30        # chart files older than this may be cleaned up
DB_TIMEOUT_SECONDS = 5.0         # SQLite busy timeout
POOL_SIZE = 5                    # maximum pooled connections

DEFAULT_ADMIN_ID = "admin"
DEFAULT_ADMIN_NAME = "Administrator"
DEFAULT_ADMIN_PASSWORD = "admin123"
DEFAULT_IMPORT_PASSWORD = "changeme123"


def ensure_directories():
    """Create the output directories used by the system."""
    for key in ("data_dir", "chart_dir", "backup_dir", "export_dir", "log_dir"):
        os.makedirs(FILE_PATHS[key], exist_ok=True)
