"""Data backup and recovery for the SQLite database (files saved to data/backup)."""
import datetime
import glob
import os
import sqlite3
import threading

from config.settings import BACKUP_INTERVAL_SECONDS, BACKUP_KEEP_COUNT, FILE_PATHS
from utils.database import DB_ERRORS, db_manager, init_database
from utils.logger import log_error, log_operation, log_system_event


class BackupManager:
    """Creates, lists, restores and periodically schedules database backups."""

    REQUIRED_TABLES = {"user", "book", "user_book"}

    def __init__(self, backup_dir=None):
        self.backup_dir = backup_dir or FILE_PATHS["backup_dir"]
        self._timer = None
        self._lock = threading.Lock()
        self._interval = BACKUP_INTERVAL_SECONDS
        self._running = False

    def _copy_database(self, source_path, target_path):
        source = sqlite3.connect(source_path, timeout=10)
        target = None
        try:
            target = sqlite3.connect(target_path, timeout=10)
            source.backup(target)
            return True
        finally:
            if target is not None:
                target.close()
            source.close()

    def create_backup(self):
        """Create a timestamped backup file. Returns its path, or None on failure."""
        try:
            os.makedirs(self.backup_dir, exist_ok=True)
        except OSError as exc:
            log_error("BACKUP", f"cannot create backup directory: {exc}")
            return None
        stamp = datetime.datetime.now().strftime("%Y%m%d_%H%M%S")
        path = os.path.join(self.backup_dir, f"library_backup_{stamp}.db")
        try:
            self._copy_database(db_manager.db_path, path)
        except DB_ERRORS as exc:
            log_error("BACKUP", f"backup failed: {exc}")
            return None
        self._prune()
        log_operation("BACKUP", "system", f"created {path}")
        return path

    def _prune(self):
        files = self.list_backups()
        for old_file in files[:-BACKUP_KEEP_COUNT] if BACKUP_KEEP_COUNT > 0 else []:
            try:
                os.remove(old_file)
            except OSError as exc:
                log_error("BACKUP", f"could not remove old backup: {exc}")

    def list_backups(self):
        """Return the sorted list of backup file paths."""
        return sorted(glob.glob(os.path.join(self.backup_dir, "library_backup_*.db")))

    def _is_valid_backup(self, backup_path):
        try:
            conn = sqlite3.connect(backup_path, timeout=5)
            try:
                integrity = conn.execute("PRAGMA quick_check").fetchone()[0]
                tables = {row[0] for row in conn.execute("SELECT name FROM sqlite_master WHERE type = 'table'")}
            finally:
                conn.close()
            return integrity == "ok" and self.REQUIRED_TABLES.issubset(tables)
        except DB_ERRORS:
            return False

    def restore_backup(self, backup_path):
        """Restore the database from a backup file. A safety backup is made first. Returns bool."""
        if not backup_path or not os.path.isfile(backup_path):
            log_error("RESTORE", f"backup file not found: {backup_path}")
            return False
        if not self._is_valid_backup(backup_path):
            log_error("RESTORE", f"invalid backup file: {backup_path}")
            return False
        self.create_backup()
        with self._lock:
            db_manager.close_all()
            try:
                self._copy_database(backup_path, db_manager.db_path)
            except DB_ERRORS as exc:
                log_error("RESTORE", f"restore failed: {exc}")
                return False
            finally:
                init_database(verbose=False)
        log_operation("RESTORE", "system", f"restored from {backup_path}")
        return True

    def start_periodic_backup(self, interval_seconds=None):
        """Start automatic backups every interval (default: once a day)."""
        with self._lock:
            if self._running:
                return
            self._interval = interval_seconds or BACKUP_INTERVAL_SECONDS
            self._running = True
            self._schedule()
        log_system_event("BACKUP", f"periodic backup scheduled every {self._interval} seconds")

    def _schedule(self):
        self._timer = threading.Timer(self._interval, self._tick)
        self._timer.daemon = True
        self._timer.start()

    def _tick(self):
        try:
            self.create_backup()
        except Exception as exc:
            log_error("BACKUP_TICK", f"{exc}")
        finally:
            with self._lock:
                if self._running:
                    self._schedule()

    def stop_periodic_backup(self):
        """Cancel the periodic backup schedule."""
        with self._lock:
            self._running = False
            if self._timer is not None:
                self._timer.cancel()
                self._timer = None


backup_manager = BackupManager()
