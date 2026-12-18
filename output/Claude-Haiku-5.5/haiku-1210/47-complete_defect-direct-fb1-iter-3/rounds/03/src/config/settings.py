"""Global application settings and file locations."""
import os

PROJECT_ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", ".."))

FILE_PATHS = {
    "project_root": PROJECT_ROOT,
    "data_dir": os.path.join(PROJECT_ROOT, "data"),
    "db_file": os.path.join(PROJECT_ROOT, "data", "library.db"),
    "charts_dir": os.path.join(PROJECT_ROOT, "data", "charts"),
    "backup_dir": os.path.join(PROJECT_ROOT, "data", "backup"),
    "export_dir": os.path.join(PROJECT_ROOT, "data", "export"),
    "sample_data": os.path.join(PROJECT_ROOT, "data", "sample_data.json"),
    "log_dir": os.path.join(PROJECT_ROOT, "logs"),
    "log_file": os.path.join(PROJECT_ROOT, "logs", "system.log"),
}

# Circulation rules
LOAN_PERIOD_DAYS = 30
MAX_BORROW_LIMIT = 5
LOW_STOCK_THRESHOLD = 3

# Backup settings
BACKUP_INTERVAL_HOURS = 24

# Default administrator account created on first initialization
DEFAULT_ADMIN_ID = "admin"
DEFAULT_ADMIN_PASSWORD = "admin123"
DEFAULT_ADMIN_NAME = "Administrator"
