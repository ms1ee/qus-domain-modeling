"""Data backup, recovery and periodic automatic backup."""
import datetime
import glob
import os
import sqlite3
import threading

from config import settings
from utils.database import create_schema, db_manager
from utils.logger import log_error, log_system_event

BACKUP_PREFIX = "library_backup_"


class BackupManager:
    """Creates, lists and restores SQLite backups and runs periodic backups."""

    def __init__(self):
        self._stop_event = threading.Event()
        self._thread = None
        self._lock = threading.Lock()

    @staticmethod
    def _copy_database(source_path, destination_path):
        if not os.path.exists(source_path):
            raise FileNotFoundError(f"Database file not found: {source_path}")
        source = sqlite3.connect(source_path)
        try:
            destination = sqlite3.connect(destination_path)
            try:
                source.backup(destination)
            finally:
                destination.close()
        finally:
            source.close()

    def backup_database(self):
        """Create a timestamped backup in data/backup. Returns the file path or None."""
        try:
            settings.ensure_directories()
            stamp = datetime.datetime.now().strftime("%Y%m%d_%H%M%S_%f")
            destination = os.path.join(settings.FILE_PATHS["backup_dir"], f"{BACKUP_PREFIX}{stamp}.db")
            self._copy_database(db_manager.db_path, destination)
            log_system_event("BACKUP", f"created {destination}")
            return destination
        except (sqlite3.Error, OSError) as exc:
            log_error("BACKUP", f"{exc}")
            return None

    def list_backups(self):
        """Return backup file paths sorted from newest to oldest."""
        pattern = os.path.join(settings.FILE_PATHS["backup_dir"], f"{BACKUP_PREFIX}*.db")
        try:
            return sorted(glob.glob(pattern), reverse=True)
        except OSError as exc:
            log_error("BACKUP_LIST", f"{exc}")
            return []

    @staticmethod
    def _is_valid_backup(path):
        connection = None
        try:
            connection = sqlite3.connect(path)
            rows = connection.execute(
                "SELECT name FROM sqlite_master WHERE type = 'table' AND name IN ('user', 'book')"
            ).fetchall()
            return len(rows) == 2
        except sqlite3.Error:
            return False
        finally:
            if connection is not None:
                connection.close()

    def restore_database(self, backup_path):
        """Restore the database from a backup file. A safety backup is taken first. Returns bool."""
        try:
            if not backup_path or not os.path.isfile(backup_path):
                log_error("RESTORE", f"backup file not found: {backup_path}")
                return False
            if not self._is_valid_backup(backup_path):
                log_error("RESTORE", f"invalid backup file: {backup_path}")
                return False
            self.backup_database()
            db_manager.close_all()
            self._copy_database(backup_path, db_manager.db_path)
            create_schema()
            log_system_event("RESTORE", f"restored from {backup_path}")
            return True
        except (sqlite3.Error, OSError) as exc:
            log_error("RESTORE", f"{exc}")
            return False

    def is_running(self):
        return self._thread is not None and self._thread.is_alive()

    def start_auto_backup(self, interval_seconds=None):
        """Start a daemon thread that backs up the database periodically. Returns bool."""
        interval = interval_seconds or settings.AUTO_BACKUP_INTERVAL_SECONDS
        with self._lock:
            if self.is_running():
                return False
            self._stop_event.clear()
            self._thread = threading.Thread(
                target=self._run_loop, args=(interval,), daemon=True, name="auto-backup"
            )
            self._thread.start()
        log_system_event("AUTO_BACKUP", f"started, interval={interval}s")
        return True

    def _run_loop(self, interval):
        while not self._stop_event.wait(interval):
            self.backup_database()

    def stop_auto_backup(self):
        """Stop the periodic backup thread."""
        self._stop_event.set()
        thread = self._thread
        if thread is not None and thread.is_alive() and thread is not threading.current_thread():
            thread.join(timeout=2)


backup_manager = BackupManager()
