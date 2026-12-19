"""Global configuration for the Library Management System."""
import os

# src/config/settings.py -> project root is three levels up.
BASE_DIR = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

APP_VERSION = "1.0.0"

DATA_DIR = os.path.join(BASE_DIR, "data")
LOG_DIR = os.path.join(BASE_DIR, "logs")
CHART_DIR = os.path.join(DATA_DIR, "charts")
BACKUP_DIR = os.path.join(DATA_DIR, "backup")
EXPORT_DIR = os.path.join(DATA_DIR, "export")

FILE_PATHS = {
    "base_dir": BASE_DIR,
    "data_dir": DATA_DIR,
    "log_dir": LOG_DIR,
    "log_file": os.path.join(LOG_DIR, "system.log"),
    "chart_dir": CHART_DIR,
    "backup_dir": BACKUP_DIR,
    "export_dir": EXPORT_DIR,
    "db_file": os.path.join(DATA_DIR, "library.db"),
}

# Database settings
DB_POOL_SIZE = 5
DB_TIMEOUT_SECONDS = 10

# Circulation settings
BORROW_LIMITS = {"user": 3, "admin": 10}
LOAN_PERIOD_DAYS = 30
LOW_STOCK_THRESHOLD = 3
MAX_STOCK_QUANTITY = 100000

# Backup settings
BACKUP_INTERVAL_HOURS = 24

# Validation settings
STUDENT_ID_MIN_LEN = 4
STUDENT_ID_MAX_LEN = 12
PASSWORD_MIN_LEN = 6
PASSWORD_MAX_LEN = 20

# Default administrator created on first initialization
DEFAULT_ADMIN_ID = "admin"
DEFAULT_ADMIN_PASSWORD = "admin123"
DEFAULT_ADMIN_NAME = "Administrator"


def ensure_directories():
    """Create the output directories (data, charts, backup, export, logs) if missing."""
    for key in ("data_dir", "log_dir", "chart_dir", "backup_dir", "export_dir"):
        try:
            os.makedirs(FILE_PATHS[key], exist_ok=True)
        except OSError:
            # Reported later by the component that actually needs the directory.
            pass
