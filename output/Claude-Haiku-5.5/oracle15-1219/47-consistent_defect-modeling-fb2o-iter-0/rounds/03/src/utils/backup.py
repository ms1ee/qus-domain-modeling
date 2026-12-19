"""Database backup, recovery and periodic backup scheduling."""

import glob
import os
import sqlite3
import threading
from datetime import datetime

from config.settings import BACKUP_INTERVAL_SECONDS, DB_TIMEOUT_SECONDS, FILE_PATHS
from utils.database import db_manager, init_database
from utils.logger import log_error, log_system_event

BACKUP_PREFIX = "library_backup_"


class BackupManager:
    """Creates, lists and restores SQLite backups under data/backup."""

    def __init__(self):
        self._stop_event = threading.Event()
        self._thread = None

    def _backup_dir(self) -> str:
        path = FILE_PATHS["backup_dir"]
        os.makedirs(path, exist_ok=True)
        return path

    @staticmethod
    def _copy_database(source_path, target_path):
        source = sqlite3.connect(source_path, timeout=DB_TIMEOUT_SECONDS)
        target = None
        try:
            target = sqlite3.connect(target_path, timeout=DB_TIMEOUT_SECONDS)
            source.backup(target)
        finally:
            if target is not None:
                target.close()
            source.close()

    @staticmethod
    def _is_valid_sqlite(path) -> bool:
        conn = None
        try:
            conn = sqlite3.connect(path, timeout=DB_TIMEOUT_SECONDS)
            conn.execute("SELECT name FROM sqlite_master").fetchall()
            return True
        except sqlite3.Error:
            return False
        finally:
            if conn is not None:
                conn.close()

    def create_backup(self):
        """Create a timestamped backup; returns the file path or None."""
        try:
            stamp = datetime.now().strftime("%Y%m%d_%H%M%S")
            target = os.path.join(self._backup_dir(), f"{BACKUP_PREFIX}{stamp}.db")
            if os.path.exists(target):
                target = os.path.join(self._backup_dir(),
                                      f"{BACKUP_PREFIX}{stamp}_{datetime.now().microsecond}.db")
            self._copy_database(db_manager.db_path, target)
            log_system_event("backup", f"created backup {target}")
            return target
        except (OSError, sqlite3.Error) as exc:
            log_error("backup", str(exc))
            return None

    def list_backups(self) -> list:
        try:
            return sorted(glob.glob(os.path.join(self._backup_dir(), f"{BACKUP_PREFIX}*")))
        except OSError as exc:
            log_error("backup_list", str(exc))
            return []

    def restore_backup(self, backup_path) -> bool:
        """Replace the live database with the backup file. Returns True on success."""
        if not backup_path or not os.path.isfile(backup_path):
            log_error("restore", f"backup file not found: {backup_path}")
            return False
        if not self._is_valid_sqlite(backup_path):
            log_error("restore", f"not a valid SQLite backup: {backup_path}")
            return False
        try:
            self.create_backup()  # safety copy of the current state
            db_manager.close_all()
            self._copy_database(backup_path, db_manager.db_path)
            db_manager.close_all()
            init_database()
            log_system_event("restore", f"database restored from {backup_path}")
            return True
        except (OSError, sqlite3.Error) as exc:
            log_error("restore", str(exc))
            return False

    def start_periodic_backup(self, interval_seconds=BACKUP_INTERVAL_SECONDS) -> bool:
        if self.is_periodic_running():
            return False
        self._stop_event.clear()
        self._thread = threading.Thread(
            target=self._run_periodic, args=(interval_seconds,),
            name="periodic-backup", daemon=True,
        )
        self._thread.start()
        log_system_event("backup", f"periodic backup started every {interval_seconds} seconds")
        return True

    def _run_periodic(self, interval_seconds):
        while not self._stop_event.wait(interval_seconds):
            self.create_backup()

    def stop_periodic_backup(self):
        self._stop_event.set()

    def is_periodic_running(self) -> bool:
        return self._thread is not None and self._thread.is_alive()


backup_manager = BackupManager()
