"""Backup and recovery of the SQLite database (files saved to data/backup)."""
import glob
import os
import sqlite3
import threading
from datetime import datetime

from config.settings import BACKUP_INTERVAL_SECONDS, FILE_PATHS, MAX_BACKUPS_KEPT
from utils.database import db_manager
from utils.logger import log_error, log_system_event


class BackupService:
    def __init__(self):
        self._stop_event = threading.Event()
        self._thread = None

    def _copy_database(self, source_path, target_path):
        with db_manager.write_lock:
            source = sqlite3.connect(source_path, timeout=5.0)
            try:
                target = sqlite3.connect(target_path, timeout=5.0)
                try:
                    source.backup(target)
                finally:
                    target.close()
            finally:
                source.close()

    def list_backups(self):
        pattern = os.path.join(FILE_PATHS["backup_dir"], "library_backup_*.db")
        return sorted(glob.glob(pattern))

    def _prune_old_backups(self):
        backups = self.list_backups()
        for old in backups[:-MAX_BACKUPS_KEPT] if len(backups) > MAX_BACKUPS_KEPT else []:
            try:
                os.remove(old)
            except OSError as exc:
                log_error("backup_prune", str(exc))

    def create_backup(self):
        """Create a timestamped backup copy. Returns the backup path or None."""
        try:
            os.makedirs(FILE_PATHS["backup_dir"], exist_ok=True)
            stamp = datetime.now().strftime("%Y%m%d_%H%M%S_%f")
            target = os.path.join(FILE_PATHS["backup_dir"], f"library_backup_{stamp}.db")
            self._copy_database(db_manager.db_path, target)
            self._prune_old_backups()
            log_system_event("BACKUP", f"Backup created: {target}")
            return target
        except (sqlite3.Error, OSError) as exc:
            log_error("backup", str(exc))
            return None

    def _is_valid_backup(self, path):
        try:
            conn = sqlite3.connect(path)
            try:
                row = conn.execute(
                    "SELECT name FROM sqlite_master WHERE type = 'table' AND name = 'user'"
                ).fetchone()
            finally:
                conn.close()
            return row is not None
        except sqlite3.Error as exc:
            log_error("restore_validation", str(exc))
            return False

    def restore_backup(self, backup_path):
        """Restore the database from a backup file. A safety backup is made first."""
        if not backup_path or not os.path.isfile(backup_path):
            log_error("restore", f"Backup file not found: {backup_path}")
            return False
        if not self._is_valid_backup(backup_path):
            return False
        try:
            self.create_backup()
            self._copy_database(backup_path, db_manager.db_path)
            log_system_event("RESTORE", f"Database restored from {backup_path}")
            return True
        except (sqlite3.Error, OSError) as exc:
            log_error("restore", str(exc))
            return False

    def start_periodic_backup(self, interval_seconds=BACKUP_INTERVAL_SECONDS):
        """Start a daemon thread that backs up at startup and then periodically."""
        if self._thread is not None and self._thread.is_alive():
            return self._thread
        self._stop_event.clear()
        self._thread = threading.Thread(
            target=self._run_periodic, args=(interval_seconds,), name="backup-scheduler", daemon=True
        )
        self._thread.start()
        return self._thread

    def _run_periodic(self, interval_seconds):
        self.create_backup()
        while not self._stop_event.wait(interval_seconds):
            self.create_backup()

    def stop_periodic_backup(self):
        self._stop_event.set()


backup_service = BackupService()
