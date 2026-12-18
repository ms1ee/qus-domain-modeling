"""Database backup, restore and periodic automatic backup."""
import datetime
import glob
import os
import sqlite3
import threading

from config.settings import FILE_PATHS, ensure_directories
from utils.database import DatabaseError, db_manager
from utils.logger import log_error, log_operation, log_system_event

BACKUP_GLOB = "library_backup_*.db"


class BackupManager:
    """Creates, lists and restores SQLite backups in data/backup."""

    def __init__(self):
        self._stop_event = threading.Event()
        self._thread = None
        self._lock = threading.Lock()

    @staticmethod
    def _copy_database(source_path, target_path):
        source = sqlite3.connect(source_path, timeout=10)
        try:
            target = sqlite3.connect(target_path)
            try:
                source.backup(target)
            finally:
                target.close()
        finally:
            source.close()

    def create_backup(self):
        """Create a timestamped backup. Returns the backup file path or None on failure."""
        try:
            ensure_directories()
            stamp = datetime.datetime.now().strftime("%Y%m%d_%H%M%S_%f")
            destination = os.path.join(FILE_PATHS["backup_dir"], f"library_backup_{stamp}.db")
            self._copy_database(db_manager.db_path, destination)
        except (sqlite3.Error, OSError) as exc:
            log_error("backup_create", str(exc))
            return None
        log_operation("backup_create", "system", f"file={destination}")
        return destination

    def list_backups(self):
        """Return the sorted list of backup files."""
        try:
            return sorted(glob.glob(os.path.join(FILE_PATHS["backup_dir"], BACKUP_GLOB)))
        except OSError as exc:
            log_error("backup_list", str(exc))
            return []

    @staticmethod
    def _verify_sqlite(path):
        conn = sqlite3.connect(path)
        try:
            result = conn.execute("PRAGMA quick_check").fetchone()
            if not result or result[0] != "ok":
                raise sqlite3.DatabaseError("backup file failed integrity check")
        finally:
            conn.close()

    def restore_backup(self, backup_path):
        """Restore the database from a backup file. Returns (success, message)."""
        if not backup_path or not os.path.isfile(backup_path):
            return False, "Backup file not found."
        try:
            self._verify_sqlite(backup_path)
            safety_copy = self.create_backup()
            self._copy_database(backup_path, db_manager.db_path)
            db_manager.create_tables()
        except (sqlite3.Error, OSError) as exc:
            log_error("backup_restore", str(exc))
            return False, "Restore failed: the file is not a valid library backup."
        except DatabaseError as exc:
            log_error("backup_restore", str(exc))
            return False, "Restore failed due to a database error."
        log_operation("backup_restore", "system", f"source={backup_path}")
        note = f" A safety copy was saved to {safety_copy}." if safety_copy else ""
        return True, f"Database restored from {os.path.basename(backup_path)}.{note}"

    def _run_periodic(self, interval_seconds):
        while not self._stop_event.wait(interval_seconds):
            self.create_backup()

    def start_periodic_backup(self, interval_seconds):
        """Start a daemon thread that creates a backup every ``interval_seconds``."""
        with self._lock:
            if self._thread is not None and self._thread.is_alive():
                return
            self._stop_event.clear()
            self._thread = threading.Thread(
                target=self._run_periodic,
                args=(interval_seconds,),
                name="periodic-backup",
                daemon=True,
            )
            self._thread.start()
        log_system_event("periodic_backup", f"interval_seconds={interval_seconds}")

    def stop(self):
        """Stop the periodic backup thread."""
        self._stop_event.set()


backup_manager = BackupManager()
