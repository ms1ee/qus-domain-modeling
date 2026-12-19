"""Data backup and recovery using SQLite's online backup API."""
import os
import sqlite3
import threading
from datetime import datetime

from config.settings import BACKUP_INTERVAL_SECONDS, FILE_PATHS
from utils.database import db_manager
from utils.logger import log_error, log_system_event

BACKUP_PREFIX = "library_backup_"


class BackupService:
    def __init__(self):
        self._stop_event = threading.Event()
        self._thread = None

    def _backup_dir(self):
        os.makedirs(FILE_PATHS["backup_dir"], exist_ok=True)
        return FILE_PATHS["backup_dir"]

    def _copy_database(self, source_path, target_path):
        source = sqlite3.connect(source_path, timeout=10)
        try:
            target = sqlite3.connect(target_path, timeout=10)
            try:
                source.backup(target)
            finally:
                target.close()
        finally:
            source.close()

    def backup_database(self):
        """Create a timestamped backup in data/backup. Returns the file path or None."""
        try:
            name = f"{BACKUP_PREFIX}{datetime.now():%Y%m%d_%H%M%S_%f}.db"
            target = os.path.join(self._backup_dir(), name)
            self._copy_database(db_manager.db_path, target)
            log_system_event("backup", f"created {target}")
            return target
        except (sqlite3.Error, OSError) as exc:
            log_error("backup_database", str(exc))
            return None

    def list_backups(self):
        try:
            names = [n for n in os.listdir(self._backup_dir())
                     if n.startswith(BACKUP_PREFIX) and n.endswith(".db")]
        except OSError as exc:
            log_error("list_backups", str(exc))
            return []
        return [os.path.join(FILE_PATHS["backup_dir"], n) for n in sorted(names)]

    def restore_database(self, backup_path):
        """Restore the live database from a backup file. Creates a safety backup first."""
        if not backup_path or not os.path.isfile(backup_path):
            log_error("restore_database", f"backup file not found: {backup_path}")
            return False
        try:
            if self.backup_database() is None:
                return False
            check = sqlite3.connect(backup_path, timeout=10)
            try:
                tables = check.execute(
                    "SELECT name FROM sqlite_master WHERE type='table' AND name='user'"
                ).fetchall()
            finally:
                check.close()
            if not tables:
                log_error("restore_database", f"invalid backup file: {backup_path}")
                return False
            db_manager.reset_pool()
            self._copy_database(backup_path, db_manager.db_path)
            log_system_event("restore", f"restored from {backup_path}")
            return True
        except (sqlite3.Error, OSError) as exc:
            log_error("restore_database", str(exc))
            return False

    def start_periodic_backup(self, interval=BACKUP_INTERVAL_SECONDS):
        """Start a daemon thread that backs up the database at a fixed interval."""
        if self._thread is not None and self._thread.is_alive():
            return

        self._stop_event.clear()

        def loop():
            while not self._stop_event.wait(interval):
                self.backup_database()

        self._thread = threading.Thread(target=loop, name="periodic-backup", daemon=True)
        self._thread.start()
        log_system_event("periodic_backup", f"started with interval={interval}s")

    def stop_periodic_backup(self):
        self._stop_event.set()


backup_service = BackupService()
