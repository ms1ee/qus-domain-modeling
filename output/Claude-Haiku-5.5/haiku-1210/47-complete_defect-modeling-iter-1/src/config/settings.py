"""Central configuration: file locations, business rules and database options."""
import os

PROJECT_ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), os.pardir, os.pardir))
DATA_DIR = os.path.join(PROJECT_ROOT, "data")

FILE_PATHS = {
    "project_root": PROJECT_ROOT,
    "data_dir": DATA_DIR,
    "db_file": os.path.join(DATA_DIR, "library.db"),
    "charts_dir": os.path.join(DATA_DIR, "charts"),
    "backup_dir": os.path.join(DATA_DIR, "backup"),
    "export_dir": os.path.join(DATA_DIR, "export"),
    "log_dir": os.path.join(PROJECT_ROOT, "logs"),
}

APP_VERSION = "1.0.0"

# Circulation business rules
LOAN_PERIOD_DAYS = 30
MAX_BORROW_LIMIT = 5
LOW_STOCK_THRESHOLD = 3

# Backup schedule (seconds)
BACKUP_INTERVAL_SECONDS = 24 * 60 * 60

# Database connection pool size
DB_POOL_SIZE = 5

# Default administrator created on first start if none exists
DEFAULT_ADMIN = {
    "student_id": "admin",
    "name": "Administrator",
    "password": "admin123",
}
