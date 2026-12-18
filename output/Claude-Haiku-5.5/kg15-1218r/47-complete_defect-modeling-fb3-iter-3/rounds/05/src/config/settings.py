"""Application-wide configuration settings."""
import os

BASE_DIR = os.path.abspath(os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", ".."))
DATA_DIR = os.path.join(BASE_DIR, "data")
LOG_DIR = os.path.join(BASE_DIR, "logs")

FILE_PATHS = {
    "base_dir": BASE_DIR,
    "data_dir": DATA_DIR,
    "db_file": os.path.join(DATA_DIR, "library.db"),
    "charts_dir": os.path.join(DATA_DIR, "charts"),
    "backup_dir": os.path.join(DATA_DIR, "backup"),
    "export_dir": os.path.join(DATA_DIR, "export"),
    "sample_data": os.path.join(DATA_DIR, "sample_data.json"),
    "log_dir": LOG_DIR,
    "log_file": os.path.join(LOG_DIR, "system.log"),
}

LIBRARY_SETTINGS = {
    "app_version": "1.0.0",
    "max_borrow_limit": 10,
    "loan_period_days": 30,
    "low_stock_threshold": 3,
    "backup_interval_hours": 24,
    "db_pool_size": 5,
    "default_admin_id": "admin",
    "default_admin_name": "Administrator",
    "default_admin_password": "admin123",
}
