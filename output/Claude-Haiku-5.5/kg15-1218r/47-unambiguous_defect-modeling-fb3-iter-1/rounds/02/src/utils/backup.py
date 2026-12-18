"""Data backup and recovery for the SQLite database, with periodic automatic backups."""
import os
import sqlite3
import threading
import time
from datetime import datetime

from config.settings import BACKUP_INTERVAL_HOURS, FILE_PATHS
from utils.database import db_manager, init_database
from utils.logger import log_error, log_system_event

BACKUP_PREFIX = "library_backup_"
BACKUP_SUFFIX = ".db"


class BackupManager:
    def __init__(self):
        self._stop_event = threading.Event()
        self._thread = None
        self._lock = threading.Lock()

    def list_backups(self):
        """Return backup file paths, newest first."""
        directory = FILE_PATHS["backup_dir"]
        try:
            names = [n for n in os.listdir(directory)
                     if n.startswith(BACKUP_PREFIX) and n.endswith(BACKUP_SUFFIX)]
        except OSError:
            return []
        return [os.path.join(directory, n) for n in sorted(names, reverse=True)]

    def create_backup(self):
        """Create a consistent copy of the database. Returns the backup path or None."""
        try:
            os.makedirs(FILE_PATHS["backup_dir"], exist_ok=True)
            stamp = datetime.now().strftime("%Y%m%d_%H%M%S_%f")
            dest = os.path.join(FILE_PATHS["backup_dir"], f"{BACKUP_PREFIX}{stamp}{BACKUP_SUFFIX}")
            source = sqlite3.connect(db_manager.db_path, timeout=10)
            try:
                target = sqlite3.connect(dest)
                try:
                    source.backup(target)
                finally:
                    target.close()
            finally:
                source.close()
            log_system_event("BACKUP", f"backup created: {dest}")
            return dest
        except (OSError, sqlite3.Error) as exc:
            log_error("BACKUP", f"backup failed: {exc}")
            return None

    @staticmethod
    def _is_valid_database(path):
        try:
            conn = sqlite3.connect(path, timeout=5)
            try:
                result = conn.execute("PRAGMA integrity_check").fetchone()
            finally:
                conn.close()
            return bool(result and result[0] == "ok")
        except sqlite3.Error:
            return False

    def restore_backup(self, backup_path):
        """Restore the database from a backup file. Returns True on success."""
        if not backup_path or not os.path.isfile(backup_path):
            log_error("RESTORE", f"backup file not found: {backup_path}")
            return False
        if not self._is_valid_database(backup_path):
            log_error("RESTORE", f"backup file is not a valid database: {backup_path}")
            return False
        self.create_backup()  # safety copy of the current state
        try:
            db_manager.close_all()
            source = sqlite3.connect(backup_path, timeout=10)
            try:
                target = sqlite3.connect(db_manager.db_path, timeout=10)
                try:
                    source.backup(target)
                finally:
                    target.close()
            finally:
                source.close()
        except (OSError, sqlite3.Error) as exc:
            log_error("RESTORE", f"restore failed: {exc}")
            return False
        init_database()
        log_system_event("RESTORE", f"database restored from {backup_path}")
        return True

    def _latest_backup_age(self):
        backups = self.list_backups()
        if not backups:
            return float("inf")
        try:
            return time.time() - os.path.getmtime(backups[0])
        except OSError:
            return float("inf")

    def _loop(self, interval_seconds):
        if self._latest_backup_age() >= interval_seconds:
            self.create_backup()
        while not self._stop_event.wait(interval_seconds):
            self.create_backup()

    def start_periodic_backup(self, interval_hours=BACKUP_INTERVAL_HOURS):
        """Start a daemon thread performing automatic backups. Returns False if already running."""
        with self._lock:
            if self._thread is not None and self._thread.is_alive():
                return False
            self._stop_event.clear()
            self._thread = threading.Thread(
                target=self._loop, args=(interval_hours * 3600,),
                name="backup-thread", daemon=True)
            self._thread.start()
        log_system_event("BACKUP", f"periodic backup every {interval_hours} hour(s)")
        return True

    def stop(self):
        self._stop_event.set()


backup_manager = BackupManager()
