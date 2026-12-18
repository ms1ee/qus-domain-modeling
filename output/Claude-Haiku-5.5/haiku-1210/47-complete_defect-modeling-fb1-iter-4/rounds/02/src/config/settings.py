"""Central application settings and file locations."""
import os
from pathlib import Path

# src/config/settings.py -> project root is two levels above src/
ROOT_DIR = Path(__file__).resolve().parents[2]

FILE_PATHS = {
    "root_dir": str(ROOT_DIR),
    "data_dir": str(ROOT_DIR / "data"),
    "db_file": str(ROOT_DIR / "data" / "library.db"),
    "charts_dir": str(ROOT_DIR / "data" / "charts"),
    "backup_dir": str(ROOT_DIR / "data" / "backup"),
    "export_dir": str(ROOT_DIR / "data" / "exports"),
    "log_dir": str(ROOT_DIR / "logs"),
    "log_file": str(ROOT_DIR / "logs" / "system.log"),
}

# Database settings (SQLite is the default and only available mode)
DB_TIMEOUT_SECONDS = 10
CONNECTION_POOL_SIZE = 5

# Business rules
MAX_BORROW_LIMIT = 5          # maximum active loans per user
LOAN_PERIOD_DAYS = 30         # default loan period
LOW_STOCK_THRESHOLD = 3       # books with stock below this are reported

# Backup settings
AUTO_BACKUP_INTERVAL_SECONDS = 24 * 60 * 60

# Default administrator created on first initialisation
DEFAULT_ADMIN_ID = "admin"
DEFAULT_ADMIN_PASSWORD = "admin123"


def ensure_directories():
    """Create the data, chart, backup, export and log directories if missing."""
    for key in ("data_dir", "charts_dir", "backup_dir", "export_dir", "log_dir"):
        try:
            os.makedirs(FILE_PATHS[key], exist_ok=True)
        except OSError as exc:
            print(f"Warning: could not create directory {FILE_PATHS[key]}: {exc}")


ensure_directories()
