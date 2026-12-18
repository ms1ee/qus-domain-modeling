"""Global configuration for the Library Management System."""
import os

APP_NAME = "Library Management System"
APP_VERSION = "1.0.0"

SRC_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
PROJECT_ROOT = os.path.dirname(SRC_DIR)

DATA_DIR = os.path.join(PROJECT_ROOT, "data")
LOG_DIR = os.path.join(PROJECT_ROOT, "logs")

FILE_PATHS = {
    "project_root": PROJECT_ROOT,
    "data_dir": DATA_DIR,
    "db_file": os.path.join(DATA_DIR, "library.db"),
    "backup_dir": os.path.join(DATA_DIR, "backup"),
    "charts_dir": os.path.join(DATA_DIR, "charts"),
    "export_dir": os.path.join(DATA_DIR, "export"),
    "log_dir": LOG_DIR,
    "log_file": os.path.join(LOG_DIR, "system.log"),
}

BUSINESS_RULES = {
    "user_borrow_limit": 3,
    "admin_borrow_limit": 10,
    "loan_period_days": 30,
    "low_stock_threshold": 3,
    "student_id_min_len": 3,
    "student_id_max_len": 10,
    "password_min_len": 6,
    "password_max_len": 32,
    "name_max_len": 20,
    "tel_max_len": 30,
    "book_id_max_len": 30,
    "book_name_max_len": 30,
    "author_max_len": 20,
    "category_max_len": 10,
    "publisher_max_len": 30,
}

BACKUP_INTERVAL_SECONDS = 24 * 60 * 60
DB_CONNECTION_POOL_SIZE = 5
DB_TIMEOUT_SECONDS = 10


def ensure_directories():
    """Create every output directory used by the system."""
    for key in ("data_dir", "backup_dir", "charts_dir", "export_dir", "log_dir"):
        os.makedirs(FILE_PATHS[key], exist_ok=True)
