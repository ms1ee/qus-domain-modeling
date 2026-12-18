"""Database backup, restore, and periodic automatic backups."""
import glob
import os
import sqlite3
import threading
from datetime import datetime

from config import settings
from utils.database import db_manager
from utils.logger import log_system_event, log_error

SQLITE_HEADER = b"SQLite format 3\x00"


class BackupService:
    """Creates and restores SQLite backups under data/backup."""

    def __init__(self):
        self._stop_event = threading.Event()
        self._thread = None

    @staticmethod
    def _unique_backup_path() -> str:
        directory = settings.FILE_PATHS["backup_dir"]
        stamp = datetime.now().strftime("%Y%m%d_%H%M%S")
        path = os.path.join(directory, f"library_backup_{stamp}.db")
        counter = 1
        while os.path.exists(path):
            path = os.path.join(directory, f"library_backup_{stamp}_{counter}.db")
            counter += 1
        return path

    def create_backup(self):
        """Create a backup copy of the database. Returns the backup path or None."""
        source = dest = None
        try:
            os.makedirs(settings.FILE_PATHS["backup_dir"], exist_ok=True)
            target = self._unique_backup_path()
            source = sqlite3.connect(db_manager.db_path, timeout=settings.DB_TIMEOUT_SECONDS)
            dest = sqlite3.connect(target)
            source.backup(dest)
            log_system_event("backup", f"Backup created: {target}")
            return target
        except (sqlite3.Error, OSError) as exc:
            log_error("backup", str(exc))
            return None
        finally:
            if dest is not None:
                dest.close()
            if source is not None:
                source.close()

    @staticmethod
    def _is_sqlite_file(path) -> bool:
        try:
            with open(path, "rb") as handle:
                return handle.read(16) == SQLITE_HEADER
        except OSError:
            return False

    def restore_backup(self, backup_path) -> bool:
        """Replace the active database with a backup file. A safety backup is taken first."""
        if not backup_path or not os.path.isfile(backup_path):
            log_error("restore", f"Backup file not found: {backup_path}")
            return False
        if not self._is_sqlite_file(backup_path):
            log_error("restore", f"Not a valid SQLite backup: {backup_path}")
            return False
        if self.create_backup() is None:
            log_error("restore", "Safety backup failed; restore aborted.")
            return False
        source = dest = None
        try:
            db_manager.reset_pool()
            source = sqlite3.connect(backup_path)
            dest = sqlite3.connect(db_manager.db_path)
            source.backup(dest)
            log_system_event("restore", f"Database restored from {backup_path}")
            return True
        except (sqlite3.Error, OSError) as exc:
            log_error("restore", str(exc))
            return False
        finally:
            if dest is not None:
                dest.close()
            if source is not None:
                source.close()

    def list_backups(self) -> list:
        pattern = os.path.join(settings.FILE_PATHS["backup_dir"], "library_backup_*.db")
        try:
            return sorted(glob.glob(pattern), reverse=True)
        except OSError:
            return []

    def start_auto_backup(self, interval_seconds=None) -> bool:
        if self._thread is not None and self._thread.is_alive():
            return False
        interval = interval_seconds or settings.AUTO_BACKUP_INTERVAL_SECONDS
        self._stop_event.clear()
        self._thread = threading.Thread(target=self._auto_loop, args=(interval,),
                                        name="auto-backup", daemon=True)
        self._thread.start()
        return True

    def _auto_loop(self, interval):
        while not self._stop_event.wait(interval):
            self.create_backup()

    def stop_auto_backup(self) -> None:
        self._stop_event.set()


backup_service = BackupService()
