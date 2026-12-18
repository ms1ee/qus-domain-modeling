"""Application-wide configuration settings.

All paths are relative to the working directory, which is the parent
directory of src/ when the program is started with ``python src/main.py``.
"""

import os

APP_NAME = "Library Management System"
APP_VERSION = "1.0.0"

FILE_PATHS = {
    "data_dir": "data",
    "db_file": os.path.join("data", "library.db"),
    "chart_dir": os.path.join("data", "charts"),
    "backup_dir": os.path.join("data", "backup"),
    "export_dir": os.path.join("data", "export"),
    "log_dir": "logs",
    "log_file": os.path.join("logs", "system.log"),
}

# Circulation rules
BORROW_LIMITS = {"user": 5, "admin": 10}
LOAN_PERIOD_DAYS = 30
LOW_STOCK_THRESHOLD = 3

# Backup rules
AUTO_BACKUP_INTERVAL_SECONDS = 24 * 60 * 60

# Database
DB_POOL_SIZE = 5

# Validation limits
STUDENT_ID_MIN_LENGTH = 4
STUDENT_ID_MAX_LENGTH = 20
PASSWORD_MIN_LENGTH = 6
PASSWORD_MAX_LENGTH = 20
NAME_MAX_LENGTH = 20
TEL_MAX_LENGTH = 30
BOOK_ID_MAX_LENGTH = 30
BOOK_TITLE_MAX_LENGTH = 30
AUTHOR_MAX_LENGTH = 20
CATEGORY_MAX_LENGTH = 10
PUBLISHER_MAX_LENGTH = 30

# Default administrator created on first start (change the password after first login)
DEFAULT_ADMIN_ID = "admin"
DEFAULT_ADMIN_PASSWORD = "admin123"
DEFAULT_ADMIN_NAME = "Administrator"
