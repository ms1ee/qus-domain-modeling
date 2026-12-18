"""Data backup, recovery and periodic automatic backups (data/backup)."""
import glob
import os
import sqlite3
import threading
from datetime import datetime

from config.settings import BACKUP_SETTINGS, FILE_PATHS
from utils.database import db_manager
from utils.logger import log_error, log_operation


class BackupService:
    """Creates and restores SQLite database snapshots."""

    FILE_PATTERN = "library_backup_*.db"

    def __init__(self):
        self._timer = None
        self._lock = threading.Lock()
        self._running = False
        self._interval = BACKUP_SETTINGS["interval_seconds"]

    @staticmethod
    def _copy_database(source, target):
        src = sqlite3.connect(source)
        dst = sqlite3.connect(target)
        try:
            src.backup(dst)
        finally:
            dst.close()
            src.close()

    def backup_database(self):
        """Create a timestamped backup. Returns the backup path or None on failure."""
        target = None
        try:
            os.makedirs(FILE_PATHS["backup_dir"], exist_ok=True)
            stamp = datetime.now().strftime("%Y%m%d_%H%M%S_%f")
            target = os.path.join(FILE_PATHS["backup_dir"], f"library_backup_{stamp}.db")
            self._copy_database(db_manager.db_path, target)
        except (OSError, sqlite3.Error) as exc:
            log_error("BACKUP", f"backup failed: {exc}")
            return None
        log_operation("BACKUP", "system", f"backup created: {target}")
        self._prune()
        return target

    def restore_database(self, backup_path):
        """Replace the live database with a backup file. Returns True on success."""
        if not backup_path or not os.path.isfile(backup_path):
            log_error("RESTORE", f"backup file not found: {backup_path}")
            return False
        try:
            check = sqlite3.connect(backup_path)
            try:
                integrity = check.execute("PRAGMA integrity_check").fetchone()[0]
                tables = {row[0] for row in check.execute(
                    "SELECT name FROM sqlite_master WHERE type = 'table'").fetchall()}
            finally:
                check.close()
            if integrity != "ok" or not {"user", "book", "user_book"}.issubset(tables):
                log_error("RESTORE", f"invalid backup file: {backup_path}")
                return False
            self.backup_database()  # safety snapshot of current data
            db_manager.reset_pool()
            self._copy_database(backup_path, db_manager.db_path)
            db_manager.create_tables()
        except (OSError, sqlite3.Error) as exc:
            log_error("RESTORE", f"restore failed: {exc}")
            return False
        log_operation("RESTORE", "system", f"database restored from {backup_path}")
        return True

    def list_backups(self):
        """Return backup files, newest first."""
        try:
            files = glob.glob(os.path.join(FILE_PATHS["backup_dir"], self.FILE_PATTERN))
        except OSError:
            return []
        return sorted(files, reverse=True)

    def _prune(self):
        keep = BACKUP_SETTINGS["keep_count"]
        for old in self.list_backups()[keep:]:
            try:
                os.remove(old)
            except OSError as exc:
                log_error("BACKUP", f"could not remove old backup {old}: {exc}")

    # ----- periodic automatic backups -----------------------------------------------
    def start_auto_backup(self, interval_seconds=None):
        with self._lock:
            self._interval = interval_seconds or BACKUP_SETTINGS["interval_seconds"]
            self._running = True
            self._schedule_locked()

    def _schedule_locked(self):
        if not self._running:
            return
        self._timer = threading.Timer(self._interval, self._on_timer)
        self._timer.daemon = True
        self._timer.start()

    def _on_timer(self):
        try:
            self.backup_database()
        except Exception as exc:
            log_error("BACKUP", f"automatic backup error: {exc}")
        with self._lock:
            self._schedule_locked()

    def stop_auto_backup(self):
        with self._lock:
            self._running = False
            if self._timer is not None:
                self._timer.cancel()
                self._timer = None


backup_service = BackupService()
