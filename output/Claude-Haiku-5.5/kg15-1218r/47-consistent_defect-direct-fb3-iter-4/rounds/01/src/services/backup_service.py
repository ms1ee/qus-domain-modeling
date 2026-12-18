"""Database backup, restore and periodic automatic backup."""
import glob
import os
import sqlite3
import threading
from datetime import datetime

from config.settings import BACKUP_DIR, BACKUP_KEEP_COUNT
from utils.database import db_manager
from utils.logger import log_error, log_operation, log_system_event

REQUIRED_TABLES = {"user", "book", "user_book"}


class BackupService:
    def __init__(self):
        self._stop_event = threading.Event()
        self._lock = threading.Lock()

    def _copy_database(self, source_path, target_path):
        source = sqlite3.connect(source_path, timeout=10)
        target = None
        try:
            target = sqlite3.connect(target_path, timeout=10)
            source.backup(target)
        finally:
            if target is not None:
                target.close()
            source.close()

    def list_backups(self):
        try:
            files = glob.glob(os.path.join(BACKUP_DIR, "library_backup_*.db"))
        except OSError:
            return []
        return sorted(files)

    def _prune_old_backups(self):
        backups = self.list_backups()
        for old in backups[:-BACKUP_KEEP_COUNT] if BACKUP_KEEP_COUNT > 0 else []:
            try:
                os.remove(old)
            except OSError as exc:
                log_error("backup prune", f"{old}: {exc}")

    def backup_database(self, actor="system"):
        """Create a timestamped copy of the database. Returns the path or None."""
        try:
            os.makedirs(BACKUP_DIR, exist_ok=True)
            stamp = datetime.now().strftime("%Y%m%d_%H%M%S_%f")
            path = os.path.join(BACKUP_DIR, f"library_backup_{stamp}.db")
            with self._lock:
                self._copy_database(db_manager.db_path, path)
            self._prune_old_backups()
            log_operation("backup", actor, f"Database backed up to {path}")
            return path
        except (sqlite3.Error, OSError) as exc:
            log_error("backup", str(exc))
            return None

    def _is_valid_backup(self, path):
        conn = None
        try:
            conn = sqlite3.connect(path, timeout=10)
            rows = conn.execute("SELECT name FROM sqlite_master WHERE type = 'table'").fetchall()
            tables = {row[0] for row in rows}
            return REQUIRED_TABLES.issubset(tables)
        except sqlite3.Error as exc:
            log_error("backup validation", f"{path}: {exc}")
            return False
        finally:
            if conn is not None:
                conn.close()

    def restore_database(self, backup_path, actor="system"):
        """Restore the live database from a backup file. Returns True/False."""
        if not backup_path or not os.path.isfile(backup_path):
            log_error("restore", f"Backup file not found: {backup_path}")
            return False
        if not self._is_valid_backup(backup_path):
            return False
        safety = self.backup_database(actor)
        if safety is None:
            log_error("restore", "Safety backup failed; restore cancelled")
            return False
        try:
            with self._lock:
                self._copy_database(backup_path, db_manager.db_path)
            log_operation("restore", actor, f"Database restored from {backup_path}")
            return True
        except (sqlite3.Error, OSError) as exc:
            log_error("restore", str(exc))
            return False

    def start_auto_backup(self, interval_seconds):
        """Start a daemon thread that backs up the database every interval_seconds."""
        self._stop_event.clear()

        def _loop():
            while not self._stop_event.wait(interval_seconds):
                self.backup_database("system (automatic)")

        thread = threading.Thread(target=_loop, name="auto-backup", daemon=True)
        thread.start()
        log_system_event("auto backup", f"Scheduled every {interval_seconds} seconds")
        return thread

    def stop_auto_backup(self):
        self._stop_event.set()


backup_service = BackupService()
