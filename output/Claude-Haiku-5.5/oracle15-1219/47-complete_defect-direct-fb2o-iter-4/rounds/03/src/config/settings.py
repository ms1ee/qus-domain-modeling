"""Application-wide configuration constants and directory setup."""
import os

ROOT_DIR = os.path.abspath(
    os.path.join(os.path.dirname(os.path.abspath(__file__)), os.pardir, os.pardir)
)

FILE_PATHS = {
    "root_dir": ROOT_DIR,
    "data_dir": os.path.join(ROOT_DIR, "data"),
    "charts_dir": os.path.join(ROOT_DIR, "data", "charts"),
    "backup_dir": os.path.join(ROOT_DIR, "data", "backup"),
    "export_dir": os.path.join(ROOT_DIR, "data", "exports"),
    "log_dir": os.path.join(ROOT_DIR, "logs"),
    "log_file": os.path.join(ROOT_DIR, "logs", "system.log"),
    "sqlite_db": os.path.join(ROOT_DIR, "data", "library.db"),
}

DATABASE_CONFIG = {
    "mode": "sqlite",
    "sqlite_path": FILE_PATHS["sqlite_db"],
    "pool_size": 5,
}

# Circulation rules
BORROW_LIMIT = 10
LOAN_PERIOD_DAYS = 30
LOW_STOCK_THRESHOLD = 3

# Backup settings
BACKUP_INTERVAL_SECONDS = 24 * 60 * 60

# Default administrator account created on first start-up
ADMIN_DEFAULT_ID = "admin"
ADMIN_DEFAULT_PASSWORD = "admin123"


def ensure_directories():
    """Create the output directories used by the system (data, charts, backups, logs)."""
    for key in ("data_dir", "charts_dir", "backup_dir", "export_dir", "log_dir"):
        try:
            os.makedirs(FILE_PATHS[key], exist_ok=True)
        except OSError as exc:
            print(f"Warning: could not create directory {FILE_PATHS[key]}: {exc}")
