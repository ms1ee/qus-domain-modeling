"""Global configuration for the Library Management System."""
import os

APP_NAME = "Library Management System"

PROJECT_ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
DATA_DIR = os.path.join(PROJECT_ROOT, "data")
LOG_DIR = os.path.join(PROJECT_ROOT, "logs")

FILE_PATHS = {
    "project_root": PROJECT_ROOT,
    "data_dir": DATA_DIR,
    "db_path": os.path.join(DATA_DIR, "library.db"),
    "chart_dir": os.path.join(DATA_DIR, "charts"),
    "backup_dir": os.path.join(DATA_DIR, "backup"),
    "export_dir": os.path.join(DATA_DIR, "export"),
    "log_dir": LOG_DIR,
    "log_file": os.path.join(LOG_DIR, "system.log"),
}

# Business rules
LOAN_LIMIT = 4                 # maximum number of books a reader may hold at once
LOAN_PERIOD_DAYS = 30          # default loan period
LOW_STOCK_THRESHOLD = 3        # books with stock below this value are reported

# Database settings
DB_POOL_SIZE = 5
DB_TIMEOUT_SECONDS = 10

# Backup settings
BACKUP_INTERVAL_HOURS = 24

# Default administrator account created on first run (change the password after first login)
DEFAULT_ADMIN_ID = "admin"
DEFAULT_ADMIN_NAME = "Administrator"
DEFAULT_ADMIN_PASSWORD = "admin123"


def ensure_directories() -> None:
    """Create all output directories used by the system."""
    for key in ("data_dir", "chart_dir", "backup_dir", "export_dir", "log_dir"):
        os.makedirs(FILE_PATHS[key], exist_ok=True)
