"""Global configuration settings. Paths are relative to the working directory (parent of src/)."""
import os

BASE_DIR = os.path.abspath(os.getcwd())
DATA_DIR = os.path.join(BASE_DIR, "data")
LOG_DIR = os.path.join(BASE_DIR, "logs")

FILE_PATHS = {
    "base_dir": BASE_DIR,
    "data_dir": DATA_DIR,
    "log_dir": LOG_DIR,
    "log_file": os.path.join(LOG_DIR, "system.log"),
    "db_file": os.path.join(DATA_DIR, "library.db"),
    "charts_dir": os.path.join(DATA_DIR, "charts"),
    "backup_dir": os.path.join(DATA_DIR, "backup"),
    "export_dir": os.path.join(DATA_DIR, "export"),
}

LOAN_PERIOD_DAYS = 30
MAX_BORROW_LIMIT = 5
LOW_STOCK_THRESHOLD = 3
DB_POOL_SIZE = 5
BACKUP_INTERVAL_SECONDS = 24 * 60 * 60
MAX_INPUT_LENGTH = 200

DEFAULT_ADMIN_ID = "admin"
DEFAULT_ADMIN_PASSWORD = "admin123"


def _ensure_output_directories():
    """Create the output directories required by the PRD (ignored if the location is not writable)."""
    for key in ("data_dir", "log_dir", "charts_dir", "backup_dir", "export_dir"):
        try:
            os.makedirs(FILE_PATHS[key], exist_ok=True)
        except OSError:
            pass


_ensure_output_directories()
