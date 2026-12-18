"""Database backup, restore and periodic automatic backup."""
import glob
import os
import sqlite3
import threading
from datetime import datetime

from config.settings import BACKUP_INTERVAL_SECONDS, BACKUP_KEEP_COUNT, FILE_PATHS
from services.auth_service import auth_service
from utils.database import DatabaseError, db_manager
from utils.logger import log_error, log_operation, log_system_event

BACKUP_PREFIX = "library_backup_"


class BackupService:
    """Creates, lists and restores SQLite database backups."""

    def __init__(self):
        self._stop_event = threading.Event()
        self._thread = None
        self.last_backup_path = None

    def _backup_dir(self):
        os.makedirs(FILE_PATHS["backup_dir"], exist_ok=True)
        return FILE_PATHS["backup_dir"]

    def _copy_database(self, source_path, target_path):
        source = sqlite3.connect(source_path)
        target = None
        try:
            target = sqlite3.connect(target_path)
            source.backup(target)
        finally:
            source.close()
            if target is not None:
                target.close()

    def _prune(self):
        files = sorted(glob.glob(os.path.join(self._backup_dir(), BACKUP_PREFIX + "*.db")))
        for old in files[:-BACKUP_KEEP_COUNT] if BACKUP_KEEP_COUNT else []:
            try:
                os.remove(old)
            except OSError as exc:
                log_error("backup_prune", f"{old}: {exc}")

    def create_backup(self):
        """Create a timestamped backup in data/backup. Returns the path or None."""
        try:
            stamp = datetime.now().strftime("%Y%m%d_%H%M%S_%f")
            path = os.path.join(self._backup_dir(), f"{BACKUP_PREFIX}{stamp}.db")
            self._copy_database(db_manager.db_path, path)
            self._prune()
        except (OSError, sqlite3.Error) as exc:
            log_error("backup", str(exc))
            return None
        self.last_backup_path = path
        log_system_event("backup_created", path)
        log_operation("backup_database", auth_service.actor_id(), f"Backup created: {path}")
        return path

    def list_backups(self):
        """Backup files in data/backup, newest first."""
        try:
            files = glob.glob(os.path.join(self._backup_dir(), BACKUP_PREFIX + "*.db"))
        except OSError as exc:
            log_error("list_backups", str(exc))
            return []
        return sorted(files, reverse=True)

    def _is_valid_sqlite(self, path):
        conn = None
        try:
            conn = sqlite3.connect(path)
            conn.execute("SELECT name FROM sqlite_master LIMIT 1").fetchall()
            return True
        except sqlite3.Error:
            return False
        finally:
            if conn is not None:
                conn.close()

    def restore_backup(self, backup_path):
        """Restore the database from a backup file. Returns (success, message)."""
        if not backup_path or not os.path.isfile(backup_path):
            return False, "Backup file not found."
        if not self._is_valid_sqlite(backup_path):
            return False, "The selected file is not a valid SQLite backup."
        safety = self.create_backup()
        try:
            self._copy_database(backup_path, db_manager.db_path)
        except (OSError, sqlite3.Error) as exc:
            log_error("restore", str(exc))
            return False, "Restore failed. See logs/system.log for details."
        try:
            db_manager.init_schema()
        except DatabaseError as exc:
            return False, str(exc)
        log_operation("restore_backup", auth_service.actor_id(), f"Restored from {backup_path}")
        message = "Database restored successfully."
        if safety:
            message += f" Pre-restore snapshot: {safety}"
        return True, message

    def start_periodic_backup(self, interval_seconds=BACKUP_INTERVAL_SECONDS):
        """Start a daemon thread that backs up the database periodically."""
        if self._thread is not None and self._thread.is_alive():
            return self._thread
        self._stop_event.clear()

        def worker():
            while not self._stop_event.wait(interval_seconds):
                try:
                    self.create_backup()
                except Exception as exc:  # keep the scheduler alive
                    log_error("periodic_backup", repr(exc))

        self._thread = threading.Thread(target=worker, name="periodic-backup", daemon=True)
        self._thread.start()
        log_system_event("periodic_backup", f"Started with interval {interval_seconds} seconds")
        return self._thread

    def stop_periodic_backup(self):
        self._stop_event.set()


backup_service = BackupService()
