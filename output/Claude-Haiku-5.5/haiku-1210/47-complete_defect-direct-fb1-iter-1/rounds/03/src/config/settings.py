"""Application-wide settings and file locations."""
import os

from config.database import DATABASE_CONFIG

PROJECT_ROOT = os.path.abspath(
    os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "..")
)
DATA_DIR = os.path.join(PROJECT_ROOT, "data")

FILE_PATHS = {
    "project_root": PROJECT_ROOT,
    "data_dir": DATA_DIR,
    "db_file": os.path.join(DATA_DIR, DATABASE_CONFIG["sqlite"]["file_name"]),
    "chart_dir": os.path.join(DATA_DIR, "charts"),
    "backup_dir": os.path.join(DATA_DIR, "backup"),
    "export_dir": os.path.join(DATA_DIR, "export"),
    "log_dir": os.path.join(PROJECT_ROOT, "logs"),
}

DB_TIMEOUT = DATABASE_CONFIG["sqlite"]["timeout_seconds"]
POOL_SIZE = DATABASE_CONFIG["sqlite"]["pool_size"]

LOAN_LIMIT = 5                      # Maximum number of books a user may borrow at once
LOAN_PERIOD_DAYS = 30               # Default loan period (configurable)
LOW_STOCK_THRESHOLD = 3             # Books with current stock below this are "insufficient"
BACKUP_INTERVAL_SECONDS = 24 * 60 * 60  # Automatic backup interval (daily)

DEFAULT_ADMIN_ID = "admin"
DEFAULT_ADMIN_PASSWORD = "admin123"  # Change this password after the first login
DEFAULT_IMPORT_PASSWORD = "123456"   # Used when an imported user record has no password


def ensure_directories():
    """Create all output directories used by the program."""
    for key in ("data_dir", "chart_dir", "backup_dir", "export_dir", "log_dir"):
        os.makedirs(FILE_PATHS[key], exist_ok=True)
