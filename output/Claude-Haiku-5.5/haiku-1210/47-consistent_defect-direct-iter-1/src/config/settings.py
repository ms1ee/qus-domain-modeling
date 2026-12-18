"""Global path and business-rule settings."""

import os

SRC_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
PROJECT_ROOT = os.path.dirname(SRC_DIR)
DATA_DIR = os.path.join(PROJECT_ROOT, "data")

FILE_PATHS = {
    "project_root": PROJECT_ROOT,
    "data_dir": DATA_DIR,
    "backup_dir": os.path.join(DATA_DIR, "backup"),
    "chart_dir": os.path.join(DATA_DIR, "charts"),
    "export_dir": os.path.join(DATA_DIR, "export"),
    "log_dir": os.path.join(PROJECT_ROOT, "logs"),
}

BUSINESS_RULES = {
    "regular_borrow_limit": 5,
    "admin_borrow_limit": 10,
    "max_copies_per_user_book": 2,
    "loan_period_days": 30,
    "low_stock_threshold": 5,
    "backup_interval_hours": 24,
}


def ensure_directories():
    """Create the output directories (data, backup, charts, export, logs)."""
    for key, path in FILE_PATHS.items():
        if key == "project_root":
            continue
        try:
            os.makedirs(path, exist_ok=True)
        except OSError as exc:
            print(f"Warning: cannot create directory {path}: {exc}")


ensure_directories()
