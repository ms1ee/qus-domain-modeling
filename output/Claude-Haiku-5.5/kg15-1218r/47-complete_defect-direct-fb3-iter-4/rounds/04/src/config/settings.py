"""Global configuration settings for the library management system."""
import os

PROJECT_ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
DATA_DIR = os.path.join(PROJECT_ROOT, "data")
LOG_DIR = os.path.join(PROJECT_ROOT, "logs")

FILE_PATHS = {
    "project_root": PROJECT_ROOT,
    "data_dir": DATA_DIR,
    "db_file": os.path.join(DATA_DIR, "library.db"),
    "log_dir": LOG_DIR,
    "log_file": os.path.join(LOG_DIR, "system.log"),
    "chart_dir": os.path.join(DATA_DIR, "charts"),
    "backup_dir": os.path.join(DATA_DIR, "backup"),
    "export_dir": os.path.join(DATA_DIR, "exports"),
}

# Circulation constraints (configurable)
MAX_BORROW_LIMIT = 10
LOAN_PERIOD_DAYS = 30
LOW_STOCK_THRESHOLD = 3

# Maintenance
BACKUP_INTERVAL_HOURS = 24
CHART_RETENTION_DAYS = 7

DATE_FORMAT = "%Y-%m-%d"
BACK_TOKEN = "/back"

DEFAULT_ADMIN = {
    "student_id": "admin",
    "name": "Administrator",
    "password": "Admin@123",
    "tel": None,
}


def ensure_directories():
    """Create all output directories. Returns False if a directory cannot be created."""
    try:
        for key in ("data_dir", "chart_dir", "backup_dir", "export_dir", "log_dir"):
            os.makedirs(FILE_PATHS[key], exist_ok=True)
        return True
    except OSError:
        return False
