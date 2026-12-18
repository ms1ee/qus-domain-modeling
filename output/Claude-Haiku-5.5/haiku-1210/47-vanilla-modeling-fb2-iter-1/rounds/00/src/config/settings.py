"""Project-wide configuration settings.

All paths are resolved relative to the project root (the parent of ``src/``),
so the program works regardless of the current working directory.
"""

from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parents[2]
DATA_DIR = PROJECT_ROOT / "data"
CHARTS_DIR = DATA_DIR / "charts"
BACKUP_DIR = DATA_DIR / "backup"
EXPORT_DIR = DATA_DIR / "export"
LOG_DIR = PROJECT_ROOT / "logs"
LOG_FILE = LOG_DIR / "system.log"
DATABASE_PATH = DATA_DIR / "library.db"

# Circulation rules
MAX_BORROW_USER = 5
MAX_BORROW_ADMIN = 10
LOAN_PERIOD_DAYS = 30
LOW_STOCK_THRESHOLD = 3

# Backup and database settings
BACKUP_INTERVAL_HOURS = 24
DB_POOL_SIZE = 5
DB_TIMEOUT_SECONDS = 10

FILE_PATHS = {
    "project_root": str(PROJECT_ROOT),
    "data_dir": str(DATA_DIR),
    "charts_dir": str(CHARTS_DIR),
    "backup_dir": str(BACKUP_DIR),
    "export_dir": str(EXPORT_DIR),
    "log_dir": str(LOG_DIR),
    "log_file": str(LOG_FILE),
    "database": str(DATABASE_PATH),
}
