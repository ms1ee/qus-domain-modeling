"""Application-wide settings, business constants and file locations."""

import os
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parents[2]

FILE_PATHS = {
    "project_root": str(PROJECT_ROOT),
    "data_dir": str(PROJECT_ROOT / "data"),
    "db_file": str(PROJECT_ROOT / "data" / "library.db"),
    "charts_dir": str(PROJECT_ROOT / "data" / "charts"),
    "backup_dir": str(PROJECT_ROOT / "data" / "backup"),
    "export_dir": str(PROJECT_ROOT / "data" / "export"),
    "log_dir": str(PROJECT_ROOT / "logs"),
    "log_file": str(PROJECT_ROOT / "logs" / "system.log"),
}

# Borrowing limits (number of books that can be on loan at the same time)
BORROW_LIMITS = {"user": 5, "admin": 10}
LOAN_PERIOD_DAYS = 30
LOW_STOCK_THRESHOLD = 3
BACKUP_INTERVAL_HOURS = 24
CHART_RETENTION_DAYS = 30
DB_POOL_SIZE = 5

DEFAULT_ADMIN = {
    "student_id": "admin001",
    "name": "Administrator",
    "password": "admin123",
}


def ensure_directories():
    """Create the output directories required by the system."""
    for key in ("data_dir", "charts_dir", "backup_dir", "export_dir", "log_dir"):
        try:
            os.makedirs(FILE_PATHS[key], exist_ok=True)
        except OSError as exc:
            print(f"Warning: could not create directory {FILE_PATHS[key]}: {exc}")


ensure_directories()
