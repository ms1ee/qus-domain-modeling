"""Global configuration for the Library Management System."""
import os

SRC_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
BASE_DIR = os.path.dirname(SRC_DIR)

DATA_DIR = os.path.join(BASE_DIR, "data")
LOG_DIR = os.path.join(BASE_DIR, "logs")
CHART_DIR = os.path.join(DATA_DIR, "charts")
BACKUP_DIR = os.path.join(DATA_DIR, "backup")
EXPORT_DIR = os.path.join(DATA_DIR, "export")
DATABASE_PATH = os.path.join(DATA_DIR, "library.db")

FILE_PATHS = {
    "data_dir": DATA_DIR,
    "log_dir": LOG_DIR,
    "log_file": os.path.join(LOG_DIR, "system.log"),
    "chart_dir": CHART_DIR,
    "backup_dir": BACKUP_DIR,
    "export_dir": EXPORT_DIR,
    "database": DATABASE_PATH,
}

# Circulation rules
MAX_BORROW_USER = 5
MAX_BORROW_ADMIN = 10
LOAN_PERIOD_DAYS = 30
LOW_STOCK_THRESHOLD = 3

# Backup schedule (seconds)
BACKUP_INTERVAL_SECONDS = 24 * 60 * 60

# Database settings
DB_POOL_SIZE = 5
DB_TIMEOUT_SECONDS = 10

# Seed administrator created on first initialization
DEFAULT_ADMIN_ID = "admin"
DEFAULT_ADMIN_PASSWORD = "admin123"
DEFAULT_ADMIN_NAME = "Administrator"


def ensure_directories():
    """Create the output directories used by the system if they are missing."""
    for key in ("data_dir", "log_dir", "chart_dir", "backup_dir", "export_dir"):
        try:
            os.makedirs(FILE_PATHS[key], exist_ok=True)
        except OSError as exc:
            print(f"Warning: cannot create directory {FILE_PATHS[key]}: {exc}")
