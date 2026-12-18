"""Database backup, restore and periodic automatic backups."""
import glob
import os
import sqlite3
import threading
import time
from datetime import datetime

from config.settings import BACKUP_INTERVAL_SECONDS, FILE_PATHS
from utils.database import db_manager
from utils.logger import log_error, log_system_event


class BackupService:
    def __init__(self):
        self._stop_event = threading.Event()
        self._thread = None
        self._lock = threading.Lock()

    def backup_database(self):
        """Copy the live database into data/backup. Returns the backup path or None."""
        try:
            backup_dir = FILE_PATHS["backup_dir"]
            os.makedirs(backup_dir, exist_ok=True)
            stamp = datetime.now().strftime("%Y%m%d_%H%M%S_%f")
            target = os.path.join(backup_dir, f"library_backup_{stamp}.db")
            source = sqlite3.connect(db_manager.db_path, timeout=10)
            try:
                destination = sqlite3.connect(target)
                try:
                    source.backup(destination)
                finally:
                    destination.close()
            finally:
                source.close()
            log_system_event("BACKUP", f"backup created: {target}")
            return target
        except (sqlite3.Error, OSError) as exc:
            log_error("BACKUP", str(exc))
            return None

    def list_backups(self):
        pattern = os.path.join(FILE_PATHS["backup_dir"], "library_backup_*.db")
        return sorted(glob.glob(pattern))

    def restore_database(self, backup_path):
        """Replace the live database with the content of a backup file."""
        if not backup_path or not os.path.isfile(backup_path):
            return False, "Backup file not found."
        safety_copy = self.backup_database()
        try:
            source = sqlite3.connect(f"file:{backup_path}?mode=ro", uri=True)
            try:
                source.execute("SELECT COUNT(*) FROM sqlite_master").fetchone()
                destination = sqlite3.connect(db_manager.db_path, timeout=10)
                try:
                    source.backup(destination)
                finally:
                    destination.close()
            finally:
                source.close()
            db_manager.init_tables()
        except (sqlite3.Error, OSError) as exc:
            log_error("RESTORE", f"{backup_path}: {exc}")
            return False, "Restore failed: the file is not a valid database backup or cannot be read."
        log_system_event("RESTORE", f"restored from {backup_path}")
        note = f" Previous data was saved to {safety_copy}." if safety_copy else ""
        return True, f"Database restored from {os.path.basename(backup_path)}.{note}"

    def _has_recent_backup(self, interval_seconds):
        backups = self.list_backups()
        if not backups:
            return False
        newest = max(os.path.getmtime(path) for path in backups)
        return time.time() - newest < interval_seconds

    def _loop(self, interval_seconds):
        if not self._has_recent_backup(interval_seconds):
            self.backup_database()
        while not self._stop_event.wait(interval_seconds):
            self.backup_database()

    def start_periodic_backup(self, interval_seconds=BACKUP_INTERVAL_SECONDS):
        with self._lock:
            if self._thread is not None and self._thread.is_alive():
                return
            self._stop_event.clear()
            self._thread = threading.Thread(
                target=self._loop, args=(interval_seconds,), daemon=True, name="periodic-backup"
            )
            self._thread.start()
        log_system_event("BACKUP", f"periodic backup started (interval {interval_seconds}s)")

    def stop_periodic_backup(self):
        self._stop_event.set()


backup_service = BackupService()
