"""Central configuration for the Library Management System."""
import os

APP_NAME = "Library Management System"
APP_VERSION = "1.0.0"

DATABASE = {
    "mode": "sqlite",
    "sqlite_path": os.path.join("data", "library.db"),
    "pool_size": 5,
    "timeout_seconds": 10,
}

FILE_PATHS = {
    "data_dir": "data",
    "charts_dir": os.path.join("data", "charts"),
    "backup_dir": os.path.join("data", "backup"),
    "export_dir": os.path.join("data", "export"),
    "log_dir": "logs",
    "log_file": os.path.join("logs", "system.log"),
}

BUSINESS_RULES = {
    "borrow_limit_user": 5,
    "borrow_limit_admin": 10,
    "loan_period_days": 30,
    "low_stock_threshold": 3,
}

BACKUP_SETTINGS = {
    "interval_seconds": 24 * 60 * 60,
    "keep_count": 10,
}
