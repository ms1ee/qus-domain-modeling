"""Global configuration for the Library Management System."""
import os

PROJECT_ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
DATA_DIR = os.path.join(PROJECT_ROOT, "data")
DB_PATH = os.path.join(DATA_DIR, "library.db")

FILE_PATHS = {
    "project_root": PROJECT_ROOT,
    "data_dir": DATA_DIR,
    "db_file": DB_PATH,
    "chart_dir": os.path.join(DATA_DIR, "charts"),
    "backup_dir": os.path.join(DATA_DIR, "backup"),
    "export_dir": os.path.join(DATA_DIR, "export"),
    "log_dir": os.path.join(PROJECT_ROOT, "logs"),
    "log_file": os.path.join(PROJECT_ROOT, "logs", "system.log"),
}

LOAN_LIMIT = 5                      # maximum number of books a user may hold at once
LOAN_PERIOD_DAYS = 30               # default loan period
LOW_STOCK_THRESHOLD = 3             # books with fewer copies on shelf are "insufficient stock"
AUTO_BACKUP_INTERVAL_SECONDS = 24 * 60 * 60
CHART_RETENTION_DAYS = 7
DB_POOL_SIZE = 5
DB_TIMEOUT_SECONDS = 10.0
MAX_TEXT_INPUT_LENGTH = 200

# Default administrator created on first start (change the password after first login
# via User management > Update user information).
DEFAULT_ADMIN_ID = "admin"
DEFAULT_ADMIN_NAME = "Administrator"
DEFAULT_ADMIN_PASSWORD = "admin123"


def ensure_directories():
    """Create the output directories used by the system."""
    for key in ("data_dir", "chart_dir", "backup_dir", "export_dir", "log_dir"):
        os.makedirs(FILE_PATHS[key], exist_ok=True)
