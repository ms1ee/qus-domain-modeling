"""Global configuration for the Library Management System."""
import os

PROJECT_ROOT = os.path.abspath(
    os.path.join(os.path.dirname(os.path.abspath(__file__)), os.pardir, os.pardir)
)
DATA_DIR = os.path.join(PROJECT_ROOT, "data")
LOG_DIR = os.path.join(PROJECT_ROOT, "logs")

FILE_PATHS = {
    "project_root": PROJECT_ROOT,
    "data_dir": DATA_DIR,
    "backup_dir": os.path.join(DATA_DIR, "backup"),
    "chart_dir": os.path.join(DATA_DIR, "charts"),
    "export_dir": os.path.join(DATA_DIR, "export"),
    "log_dir": LOG_DIR,
    "operation_log": os.path.join(LOG_DIR, "operation.log"),
    "system_log": os.path.join(LOG_DIR, "system.log"),
    "db_file": os.path.join(DATA_DIR, "library.db"),
}

DATABASE_CONFIG = {
    "mode": "sqlite",
    "db_file": FILE_PATHS["db_file"],
    "pool_size": 5,
    "timeout": 10,
}

BUSINESS_RULES = {
    "borrow_limit_user": 5,
    "borrow_limit_admin": 10,
    # A user may not borrow the same book twice (PRD 4.1.2 duplicate borrowing rule).
    "max_copies_per_user_per_book": 1,
    "loan_period_days": 30,
    "low_stock_threshold": 5,
}

AUTO_BACKUP_INTERVAL_SECONDS = 24 * 60 * 60

# Default administrator created on first start-up. Change the password after login.
DEFAULT_ADMIN_ID = "admin"
DEFAULT_ADMIN_PASSWORD = "admin123"


def ensure_directories():
    """Create data, backup, chart, export and log directories if missing."""
    for key in ("data_dir", "backup_dir", "chart_dir", "export_dir", "log_dir"):
        try:
            os.makedirs(FILE_PATHS[key], exist_ok=True)
        except OSError as exc:
            print(f"Warning: cannot create directory {FILE_PATHS[key]}: {exc}")
