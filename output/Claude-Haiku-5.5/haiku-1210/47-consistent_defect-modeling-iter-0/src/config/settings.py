"""Global configuration for the Library Management System."""
from __future__ import annotations

import os
from pathlib import Path

ROOT_DIR = Path(__file__).resolve().parents[2]
DATA_DIR = ROOT_DIR / "data"
LOG_DIR = ROOT_DIR / "logs"

FILE_PATHS = {
    "root_dir": str(ROOT_DIR),
    "data_dir": str(DATA_DIR),
    "database": str(DATA_DIR / "library.db"),
    "backup_dir": str(DATA_DIR / "backup"),
    "charts_dir": str(DATA_DIR / "charts"),
    "export_dir": str(DATA_DIR / "exports"),
    "log_dir": str(LOG_DIR),
    "operation_log": str(LOG_DIR / "operation.log"),
    "system_log": str(LOG_DIR / "system.log"),
}

# Business constraints
MAX_BORROW_REGULAR = 5          # regular users: max simultaneous loans
MAX_BORROW_ADMIN = 10           # administrators: max simultaneous loans
MAX_SAME_BOOK_BORROW = 2        # max active copies of the same book per user
LOAN_PERIOD_DAYS = 30           # default loan period
LOW_STOCK_THRESHOLD = 5         # books with stock below this are reported

# Infrastructure
BACKUP_INTERVAL_HOURS = 24
DB_POOL_SIZE = 5
DB_TIMEOUT_SECONDS = 10

# Initial administrator account created on first start-up
DEFAULT_ADMIN_ID = "admin"
DEFAULT_ADMIN_NAME = "Administrator"
DEFAULT_ADMIN_PASSWORD = "admin123"


def ensure_directories() -> None:
    """Create the output directories (data, backup, charts, exports, logs)."""
    for key in ("data_dir", "backup_dir", "charts_dir", "export_dir", "log_dir"):
        try:
            os.makedirs(FILE_PATHS[key], exist_ok=True)
        except OSError:
            # Failures are reported later when the directory is actually used.
            pass
