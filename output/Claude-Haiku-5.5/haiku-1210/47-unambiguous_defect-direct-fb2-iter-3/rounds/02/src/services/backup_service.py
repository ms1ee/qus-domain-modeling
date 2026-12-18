"""Database backup and recovery (SQLite backup API, files stored in data/backup)."""
import os
import sqlite3
import time

from config import settings
from utils.database import db_manager, init_database
from utils.logger import log_error, log_operation, log_system_event

BACKUP_PREFIX = "library_backup_"
BACKUP_SUFFIX = ".db"
SQLITE_HEADER = b"SQLite format 3\x00"


class BackupService:
    """Creates, lists and restores database backups."""

    def __init__(self):
        self.backup_dir = settings.FILE_PATHS["backup_dir"]

    @staticmethod
    def _copy_database(source_path, target_path):
        source = sqlite3.connect(source_path, timeout=settings.DB_TIMEOUT_SECONDS)
        try:
            target = sqlite3.connect(target_path, timeout=settings.DB_TIMEOUT_SECONDS)
            try:
                source.backup(target)
            finally:
                target.close()
        finally:
            source.close()

    def create_backup(self):
        """Create a timestamped backup. Returns the backup path, or None on failure."""
        try:
            os.makedirs(self.backup_dir, exist_ok=True)
            name = f"{BACKUP_PREFIX}{time.strftime('%Y%m%d_%H%M%S')}{BACKUP_SUFFIX}"
            path = os.path.join(self.backup_dir, name)
            self._copy_database(db_manager.db_path, path)
            log_system_event("backup", f"created {path}")
            return path
        except (OSError, sqlite3.Error) as exc:
            log_error("backup", str(exc))
            return None

    def list_backups(self):
        """Return backup file paths, newest first."""
        try:
            names = [
                name for name in os.listdir(self.backup_dir)
                if name.startswith(BACKUP_PREFIX) and name.endswith(BACKUP_SUFFIX)
            ]
        except OSError:
            return []
        return [os.path.join(self.backup_dir, name) for name in sorted(names, reverse=True)]

    def restore_backup(self, path):
        """Replace the current database with a backup file. Returns (bool success, str message)."""
        if not path or not os.path.isfile(path):
            log_error("restore", f"backup file not found: {path}")
            return False, "Backup file not found."
        try:
            with open(path, "rb") as handle:
                header = handle.read(16)
        except OSError as exc:
            log_error("restore", str(exc))
            return False, f"Cannot read the backup file: {exc.strerror or exc}"
        if header != SQLITE_HEADER:
            return False, "The selected file is not a valid database backup."
        safety = self.create_backup()
        if safety is None:
            return False, "Could not create a safety backup; restore aborted."
        db_manager.close_all()
        try:
            self._copy_database(path, db_manager.db_path)
        except (OSError, sqlite3.Error) as exc:
            log_error("restore", str(exc))
            return False, f"Restore failed: {exc}"
        init_database()
        log_operation("restore", "system", f"restored from {path}; safety copy {safety}")
        return True, f"Database restored from {os.path.basename(path)}. A safety copy was saved as {os.path.basename(safety)}."


backup_service = BackupService()
