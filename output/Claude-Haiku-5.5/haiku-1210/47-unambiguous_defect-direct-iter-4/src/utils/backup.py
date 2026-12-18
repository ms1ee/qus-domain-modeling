"""Database backup, restore and periodic automatic backup."""
import fnmatch
import os
import sqlite3
import threading
from datetime import datetime

from config import settings
from utils.database import db_manager
from utils.logger import log_error, log_operation

BACKUP_PATTERN = "library_backup_*.db"


class BackupManager:
    """Creates and restores SQLite backups stored in data/backup."""

    def __init__(self):
        self._stop_event = threading.Event()
        self._thread = None

    @property
    def backup_dir(self):
        return settings.FILE_PATHS["backup_dir"]

    def create_backup(self):
        """Create a timestamped backup. Returns the backup path or None."""
        db_path = db_manager.db_path
        if not os.path.isfile(db_path):
            log_error("BACKUP", f"Database file not found: {db_path}")
            return None
        src = dst = None
        try:
            os.makedirs(self.backup_dir, exist_ok=True)
            target = os.path.join(self.backup_dir,
                                  f"library_backup_{datetime.now():%Y%m%d_%H%M%S_%f}.db")
            src = sqlite3.connect(db_path)
            dst = sqlite3.connect(target)
            src.backup(dst)
        except (sqlite3.Error, OSError) as exc:
            log_error("BACKUP", f"Backup failed: {exc}")
            return None
        finally:
            for conn in (src, dst):
                if conn is not None:
                    conn.close()
        self._prune()
        log_operation("BACKUP", "system", f"Backup created: {target}")
        return target

    def list_backups(self):
        """Return backup file paths, newest first."""
        try:
            if not os.path.isdir(self.backup_dir):
                return []
            names = [n for n in os.listdir(self.backup_dir) if fnmatch.fnmatch(n, BACKUP_PATTERN)]
        except OSError as exc:
            log_error("BACKUP_LIST", str(exc))
            return []
        return [os.path.join(self.backup_dir, n) for n in sorted(names, reverse=True)]

    def _prune(self):
        for path in self.list_backups()[settings.BACKUP_KEEP_COUNT:]:
            try:
                os.remove(path)
            except OSError as exc:
                log_error("BACKUP_PRUNE", str(exc))

    def restore_backup(self, backup_path) -> bool:
        """Replace the current database with the backup file. Returns True on success."""
        if not backup_path or not os.path.isfile(backup_path):
            log_error("RESTORE", f"Backup file not found: {backup_path}")
            return False
        try:
            check = sqlite3.connect(backup_path)
            try:
                found = check.execute(
                    "SELECT name FROM sqlite_master WHERE type='table' AND name='user'"
                ).fetchone()
            finally:
                check.close()
        except sqlite3.Error as exc:
            log_error("RESTORE", f"Invalid backup file: {exc}")
            return False
        if found is None:
            log_error("RESTORE", "Backup does not contain the library tables")
            return False

        self.create_backup()  # safety copy of the current data
        src = dst = None
        try:
            db_manager.close_all()
            src = sqlite3.connect(backup_path)
            dst = sqlite3.connect(db_manager.db_path)
            src.backup(dst)
        except (sqlite3.Error, OSError) as exc:
            log_error("RESTORE", f"Restore failed: {exc}")
            return False
        finally:
            for conn in (src, dst):
                if conn is not None:
                    conn.close()
        log_operation("RESTORE", "admin", f"Database restored from {backup_path}")
        return True

    def start_auto_backup(self, interval_seconds=None):
        """Start a daemon thread that backs up the database periodically."""
        if self.is_auto_backup_running():
            return
        interval = interval_seconds or settings.BACKUP_INTERVAL_SECONDS
        self._stop_event.clear()
        self._thread = threading.Thread(target=self._loop, args=(interval,),
                                        name="auto-backup", daemon=True)
        self._thread.start()

    def _loop(self, interval):
        while not self._stop_event.is_set():
            self.create_backup()
            if self._stop_event.wait(interval):
                break

    def stop_auto_backup(self):
        self._stop_event.set()

    def is_auto_backup_running(self) -> bool:
        return bool(self._thread and self._thread.is_alive())


backup_manager = BackupManager()
