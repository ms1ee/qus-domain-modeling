"""Global configuration settings for the Library Management System."""
import os

BASE_DIR = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", ".."))
DATA_DIR = os.path.join(BASE_DIR, "data")

FILE_PATHS = {
    "base_dir": BASE_DIR,
    "data_dir": DATA_DIR,
    "db_path": os.path.join(DATA_DIR, "library.db"),
    "charts_dir": os.path.join(DATA_DIR, "charts"),
    "backup_dir": os.path.join(DATA_DIR, "backup"),
    "export_dir": os.path.join(DATA_DIR, "export"),
    "log_dir": os.path.join(BASE_DIR, "logs"),
    "log_file": os.path.join(BASE_DIR, "logs", "system.log"),
}

MAX_LOANS_USER = 5
MAX_LOANS_ADMIN = 10
LOAN_PERIOD_DAYS = 30
LOW_STOCK_THRESHOLD = 3
MAX_RESERVATIONS_PER_BOOK = 10
MAX_POOL_SIZE = 5
AUTO_BACKUP_INTERVAL_SECONDS = 24 * 60 * 60
MIN_PASSWORD_LENGTH = 6
MAX_PASSWORD_LENGTH = 32


def ensure_directories():
    """Create the output directories (data, charts, backup, export, logs) if missing."""
    for key in ("data_dir", "charts_dir", "backup_dir", "export_dir", "log_dir"):
        try:
            os.makedirs(FILE_PATHS[key], exist_ok=True)
        except OSError:
            # The program keeps running; later file operations report their own errors.
            pass
