"""Project-wide configuration settings and directory layout."""
import os
from pathlib import Path

# src/config/settings.py -> parents[0]=config, parents[1]=src, parents[2]=project root
PROJECT_ROOT = Path(__file__).resolve().parents[2]
DATA_DIR = PROJECT_ROOT / "data"
CHARTS_DIR = DATA_DIR / "charts"
BACKUP_DIR = DATA_DIR / "backup"
EXPORT_DIR = DATA_DIR / "export"
LOG_DIR = PROJECT_ROOT / "logs"
DATABASE_FILE = DATA_DIR / "library.db"

FILE_PATHS = {
    "project_root": str(PROJECT_ROOT),
    "data_dir": str(DATA_DIR),
    "charts_dir": str(CHARTS_DIR),
    "backup_dir": str(BACKUP_DIR),
    "export_dir": str(EXPORT_DIR),
    "log_dir": str(LOG_DIR),
    "log_file": str(LOG_DIR / "system.log"),
    "database": str(DATABASE_FILE),
}

# Circulation rules
LOAN_PERIOD_DAYS = 30
MAX_BORROW_REGULAR = 5
MAX_BORROW_ADMIN = 10
LOW_STOCK_THRESHOLD = 3

# Database / backup settings
DB_POOL_SIZE = 5
DB_TIMEOUT_SECONDS = 10
AUTO_BACKUP_INTERVAL_SECONDS = 24 * 60 * 60

# Bootstrap administrator account created when no administrator exists.
DEFAULT_ADMIN_ID = "admin"
DEFAULT_ADMIN_NAME = "Administrator"
DEFAULT_ADMIN_PASSWORD = "admin123"


def ensure_directories():
    """Create the output directories (data, charts, backup, export, logs)."""
    for key in ("data_dir", "charts_dir", "backup_dir", "export_dir", "log_dir"):
        try:
            os.makedirs(FILE_PATHS[key], exist_ok=True)
        except OSError:
            pass


ensure_directories()
