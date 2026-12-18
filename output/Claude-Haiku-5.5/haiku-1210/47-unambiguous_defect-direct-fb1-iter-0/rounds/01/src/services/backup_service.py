"""Data backup, recovery and periodic automatic backups."""

import glob
import os
import sqlite3
import threading
import time
from datetime import datetime

from config.settings import AUTO_BACKUP_INTERVAL_SECONDS, FILE_PATHS, ensure_directories
from utils.database import db_manager
from utils.logger import log_error, log_system_event


class BackupService:
    def __init__(self):
        self._stop = threading.Event()
        self._thread = None

    def list_backups(self):
        """Backup files sorted from oldest to newest."""
        try:
            pattern = os.path.join(FILE_PATHS["backup_dir"], "library_backup_*.db")
            return sorted(glob.glob(pattern))
        except OSError:
            return []

    def create_backup(self):
        """Create a consistent copy of the database. Returns the backup path or None."""
        try:
            ensure_directories()
            stamp = datetime.now().strftime("%Y%m%d_%H%M%S")
            path = os.path.join(FILE_PATHS["backup_dir"], f"library_backup_{stamp}.db")
            source = sqlite3.connect(db_manager.db_path, timeout=10)
            target = None
            try:
                target = sqlite3.connect(path)
                source.backup(target)
            finally:
                if target is not None:
                    target.close()
                source.close()
            log_system_event("BACKUP", f"backup created: {path}")
            return path
        except (sqlite3.Error, OSError) as exc:
            log_error("backup", f"{type(exc).__name__}: {exc}")
            return None

    def ensure_recent_backup(self, max_age_seconds=AUTO_BACKUP_INTERVAL_SECONDS):
        """Create a backup at startup if none exists within max_age_seconds."""
        backups = self.list_backups()
        try:
            if backups and time.time() - os.path.getmtime(backups[-1]) < max_age_seconds:
                return None
        except OSError:
            pass
        return self.create_backup()

    @staticmethod
    def _is_valid_backup(path):
        conn = None
        try:
            conn = sqlite3.connect(path)
            row = conn.execute(
                "SELECT name FROM sqlite_master WHERE type = 'table' AND name = 'user'"
            ).fetchone()
            return row is not None
        except sqlite3.Error:
            return False
        finally:
            if conn is not None:
                conn.close()

    def restore_backup(self, backup_path):
        """Replace the current database with a backup. Returns (bool, message)."""
        if not backup_path or not os.path.isfile(backup_path):
            return False, "Backup file not found."
        if not self._is_valid_backup(backup_path):
            return False, "The selected file is not a valid library backup."
        safety = self.create_backup()
        source = None
        target = None
        try:
            db_manager.close_all()
            source = sqlite3.connect(backup_path)
            target = sqlite3.connect(db_manager.db_path, timeout=10)
            source.backup(target)
        except (sqlite3.Error, OSError) as exc:
            log_error("restore", f"{type(exc).__name__}: {exc}")
            return False, "Restore failed. The database may be unchanged; see the log for details."
        finally:
            if source is not None:
                source.close()
            if target is not None:
                target.close()
        log_system_event("RESTORE", f"database restored from {backup_path}")
        message = f"Database restored from {os.path.basename(backup_path)}."
        if safety:
            message += f" A safety copy was saved to {os.path.basename(safety)}."
        return True, message

    def start_auto_backup(self, interval_seconds=AUTO_BACKUP_INTERVAL_SECONDS):
        """Start a daemon thread that creates a backup every interval_seconds."""
        if self._thread and self._thread.is_alive():
            return self._thread
        self._stop.clear()

        def loop():
            while not self._stop.wait(interval_seconds):
                self.create_backup()

        self._thread = threading.Thread(target=loop, name="auto-backup", daemon=True)
        self._thread.start()
        return self._thread

    def stop_auto_backup(self):
        self._stop.set()


backup_service = BackupService()
