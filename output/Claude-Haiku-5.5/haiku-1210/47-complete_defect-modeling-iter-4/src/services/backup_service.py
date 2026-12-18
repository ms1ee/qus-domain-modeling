"""Database backup, restore and periodic automatic backup."""
import os
import sqlite3
import threading
from datetime import datetime

from config import settings
from utils.database import db_manager, init_database
from utils.logger import log_error, log_operation


class BackupService:
    """Creates and restores library_backup_*.db files in data/backup."""

    def __init__(self):
        self._stop_event = threading.Event()
        self._thread = None
        self._lock = threading.Lock()

    def backup_database(self):
        """Create a backup file. Returns its path, or None on failure."""
        try:
            backup_dir = settings.FILE_PATHS["backup_dir"]
            os.makedirs(backup_dir, exist_ok=True)
            stamp = datetime.now().strftime("%Y%m%d_%H%M%S")
            dest = os.path.join(backup_dir, f"library_backup_{stamp}.db")
            source = sqlite3.connect(db_manager.db_path, timeout=10)
            try:
                target = sqlite3.connect(dest)
                try:
                    source.backup(target)
                finally:
                    target.close()
            finally:
                source.close()
            log_operation("backup", "system", dest)
            return dest
        except (sqlite3.Error, OSError) as exc:
            log_error("backup_database", str(exc))
            return None

    def restore_database(self, backup_path):
        """Restore the database from a backup file. The current database is backed up first."""
        path = "" if backup_path is None else str(backup_path).strip()
        if not path or not os.path.isfile(path):
            log_error("restore_database", f"backup not found: {path}")
            return False
        try:
            check = sqlite3.connect(path)
            try:
                check.execute("SELECT name FROM sqlite_master").fetchall()
            finally:
                check.close()
            self.backup_database()
            db_manager.close_all()
            source = sqlite3.connect(path)
            try:
                target = sqlite3.connect(db_manager.db_path)
                try:
                    source.backup(target)
                finally:
                    target.close()
            finally:
                source.close()
            init_database()
            log_operation("restore", "system", f"restored from {path}")
            return True
        except (sqlite3.Error, OSError) as exc:
            log_error("restore_database", str(exc))
            return False

    def list_backups(self):
        backup_dir = settings.FILE_PATHS["backup_dir"]
        try:
            names = [n for n in os.listdir(backup_dir)
                     if n.startswith("library_backup_") and n.endswith(".db")]
        except OSError as exc:
            log_error("list_backups", str(exc))
            return []
        return sorted(os.path.join(backup_dir, n) for n in names)

    def start_auto_backup(self, interval_seconds=settings.AUTO_BACKUP_INTERVAL_SECONDS):
        """Start the periodic (daily by default) automatic backup thread."""
        with self._lock:
            if self.is_auto_backup_running():
                return False
            self._stop_event.clear()
            self._thread = threading.Thread(target=self._auto_loop, args=(interval_seconds,),
                                            daemon=True, name="auto-backup")
            self._thread.start()
            return True

    def _auto_loop(self, interval_seconds):
        while not self._stop_event.wait(interval_seconds):
            self.backup_database()

    def stop_auto_backup(self):
        self._stop_event.set()

    def is_auto_backup_running(self):
        return bool(self._thread is not None and self._thread.is_alive())


backup_service = BackupService()
