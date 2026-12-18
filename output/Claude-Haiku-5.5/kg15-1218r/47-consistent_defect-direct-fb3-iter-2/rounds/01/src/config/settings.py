"""Application-wide configuration constants and filesystem locations."""

import os

PROJECT_ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", ".."))

FILE_PATHS = {
    "project_root": PROJECT_ROOT,
    "data_dir": os.path.join(PROJECT_ROOT, "data"),
    "database_file": os.path.join(PROJECT_ROOT, "data", "library.db"),
    "backup_dir": os.path.join(PROJECT_ROOT, "data", "backup"),
    "chart_dir": os.path.join(PROJECT_ROOT, "data", "charts"),
    "export_dir": os.path.join(PROJECT_ROOT, "data", "export"),
    "log_dir": os.path.join(PROJECT_ROOT, "logs"),
}

DEFAULT_LOAN_DAYS = 30
MAX_BORROW_USER = 5
MAX_BORROW_ADMIN = 10
MAX_COPIES_PER_USER = 2
LOW_STOCK_THRESHOLD = 5
BACKUP_INTERVAL_SECONDS = 24 * 60 * 60
DB_POOL_SIZE = 5


def ensure_directories():
    """Create all output directories. Returns True when every directory exists."""
    all_ok = True
    for key in ("data_dir", "backup_dir", "chart_dir", "export_dir", "log_dir"):
        path = FILE_PATHS[key]
        try:
            os.makedirs(path, exist_ok=True)
        except OSError as exc:
            all_ok = False
            print(f"Warning: cannot create directory {path}: {exc}")
    return all_ok
