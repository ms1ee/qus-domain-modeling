"""Global configuration for the Library Management System."""
import os
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parents[2]

DATA_DIR = PROJECT_ROOT / "data"
CHART_DIR = DATA_DIR / "charts"
BACKUP_DIR = DATA_DIR / "backup"
EXPORT_DIR = DATA_DIR / "export"
LOG_DIR = PROJECT_ROOT / "logs"
DB_FILE = DATA_DIR / "library.db"
LOG_FILE = LOG_DIR / "system.log"

FILE_PATHS = {
    "project_root": str(PROJECT_ROOT),
    "data_dir": str(DATA_DIR),
    "chart_dir": str(CHART_DIR),
    "backup_dir": str(BACKUP_DIR),
    "export_dir": str(EXPORT_DIR),
    "log_dir": str(LOG_DIR),
    "log_file": str(LOG_FILE),
    "db_file": str(DB_FILE),
}

# Circulation business rules
MAX_BORROW_LIMIT = 10
LOAN_PERIOD_DAYS = 30
LOW_STOCK_THRESHOLD = 3

# Backup settings (daily automatic backup)
BACKUP_INTERVAL_SECONDS = 24 * 60 * 60

# Database connection pool
DB_POOL_SIZE = 5

# Default administrator created on first initialization
ADMIN_DEFAULT_ID = "admin"
ADMIN_DEFAULT_NAME = "Administrator"
ADMIN_DEFAULT_PASSWORD = "admin123"


def ensure_directories():
    """Create the output directories used by the system."""
    for path in (DATA_DIR, CHART_DIR, BACKUP_DIR, EXPORT_DIR, LOG_DIR):
        try:
            os.makedirs(path, exist_ok=True)
        except OSError:
            pass
