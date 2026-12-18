"""Central configuration: paths, database settings and business rules."""
import os

BASE_DIR = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
DATA_DIR = os.path.join(BASE_DIR, "data")
LOG_DIR = os.path.join(BASE_DIR, "logs")

FILE_PATHS = {
    "base_dir": BASE_DIR,
    "data_dir": DATA_DIR,
    "database": os.path.join(DATA_DIR, "library.db"),
    "charts_dir": os.path.join(DATA_DIR, "charts"),
    "backup_dir": os.path.join(DATA_DIR, "backup"),
    "export_dir": os.path.join(DATA_DIR, "export"),
    "log_dir": LOG_DIR,
    "log_file": os.path.join(LOG_DIR, "system.log"),
}

DB_MODE = "sqlite"
DB_TIMEOUT = 10            # seconds to wait for a locked database
POOL_SIZE = 5              # maximum pooled connections
LOAN_PERIOD_DAYS = 30      # default loan period
BORROW_LIMITS = {"user": 5, "admin": 10}
LOW_STOCK_THRESHOLD = 3    # books with fewer available copies are flagged
BACKUP_INTERVAL_SECONDS = 24 * 60 * 60
BACKUP_KEEP_COUNT = 10


def ensure_directories() -> None:
    """Create all output directories used by the system."""
    for key in ("data_dir", "charts_dir", "backup_dir", "export_dir", "log_dir"):
        os.makedirs(FILE_PATHS[key], exist_ok=True)
