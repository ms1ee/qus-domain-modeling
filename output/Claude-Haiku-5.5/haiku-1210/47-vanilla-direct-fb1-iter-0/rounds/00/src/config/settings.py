"""Global application settings and file-system locations."""

from pathlib import Path

APP_NAME = "Library Management System"
APP_VERSION = "1.0.0"

# Project root is the parent directory of src/.
PROJECT_ROOT = Path(__file__).resolve().parents[2]

FILE_PATHS = {
    "project_root": str(PROJECT_ROOT),
    "data_dir": str(PROJECT_ROOT / "data"),
    "charts_dir": str(PROJECT_ROOT / "data" / "charts"),
    "backup_dir": str(PROJECT_ROOT / "data" / "backup"),
    "export_dir": str(PROJECT_ROOT / "data" / "export"),
    "log_dir": str(PROJECT_ROOT / "logs"),
}

LIBRARY_RULES = {
    "max_borrow_user": 5,
    "max_borrow_admin": 10,
    "loan_period_days": 30,
    "low_stock_threshold": 3,
    "backup_interval_seconds": 24 * 60 * 60,
}
