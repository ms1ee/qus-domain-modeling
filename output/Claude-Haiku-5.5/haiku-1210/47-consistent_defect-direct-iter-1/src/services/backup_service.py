"""Database backup, restore and periodic automatic backup."""

import glob
import os
import sqlite3
import threading
from datetime import datetime
from pathlib import Path

from config.settings import BUSINESS_RULES, FILE_PATHS
from utils.database import db_manager
from utils.logger import get_current_operator, log_error, log_operation, log_system_event

BACKUP_PREFIX = "library_backup_"


class BackupService:
    def __init__(self):
        self._stop_event = threading.Event()
        self._thread = None
        self._lock = threading.Lock()

    @staticmethod
    def _backup_dir():
        os.makedirs(FILE_PATHS["backup_dir"], exist_ok=True)
        return FILE_PATHS["backup_dir"]

    def backup_database(self):
        """Copy the live database into data/backup. Returns the file path or None."""
        try:
            stamp = datetime.now().strftime("%Y%m%d_%H%M%S_%f")
            destination = os.path.join(self._backup_dir(), f"{BACKUP_PREFIX}{stamp}.db")
            source_conn = sqlite3.connect(db_manager.db_path, timeout=10)
            try:
                target_conn = sqlite3.connect(destination)
                try:
                    source_conn.backup(target_conn)
                finally:
                    target_conn.close()
            finally:
                source_conn.close()
            log_operation("backup", get_current_operator(), f"backup created: {destination}")
            return destination
        except (OSError, sqlite3.Error) as exc:
            log_error("backup", f"backup failed: {exc}")
            return None

    def list_backups(self):
        try:
            pattern = os.path.join(FILE_PATHS["backup_dir"], f"{BACKUP_PREFIX}*.db")
            return sorted(glob.glob(pattern))
        except OSError as exc:
            log_error("backup_list", str(exc))
            return []

    def restore_database(self, backup_path):
        """Replace the live database with a backup file. Returns (bool, message)."""
        path = os.path.abspath(str(backup_path or ""))
        if not os.path.isfile(path):
            return False, "Backup file not found."
        try:
            check = sqlite3.connect(Path(path).resolve().as_uri() + "?mode=ro", uri=True)
            try:
                tables = {row[0] for row in check.execute("SELECT name FROM sqlite_master WHERE type = 'table'")}
            finally:
                check.close()
        except sqlite3.Error as exc:
            log_error("restore", f"invalid backup file: {exc}")
            return False, "The selected file is not a valid SQLite backup."
        if not {"user", "book", "user_book"}.issubset(tables):
            return False, "The selected backup does not contain the library tables."

        self.backup_database()  # safety copy of the current data
        db_manager.reset_pool()
        try:
            source = sqlite3.connect(path)
            try:
                target = sqlite3.connect(db_manager.db_path)
                try:
                    source.backup(target)
                finally:
                    target.close()
            finally:
                source.close()
        except (OSError, sqlite3.Error) as exc:
            log_error("restore", f"restore failed: {exc}")
            return False, "Restore failed. The current database may be unchanged; see logs/system.log."
        db_manager.initialize_schema()
        log_operation("restore", get_current_operator(), f"database restored from {path}")
        return True, f"Database restored from {os.path.basename(path)}."

    def start_auto_backup(self, interval_hours=None):
        hours = float(interval_hours or BUSINESS_RULES["backup_interval_hours"])
        with self._lock:
            if self._thread is not None and self._thread.is_alive():
                return False
            self._stop_event.clear()
            self._thread = threading.Thread(
                target=self._auto_loop,
                args=(hours * 3600,),
                name="auto-backup",
                daemon=True,
            )
            self._thread.start()
        log_system_event("auto_backup", f"periodic backup every {hours} hour(s) started")
        return True

    def _auto_loop(self, interval_seconds):
        while not self._stop_event.wait(interval_seconds):
            self.backup_database()

    def stop_auto_backup(self):
        self._stop_event.set()

    def is_auto_backup_running(self):
        return self._thread is not None and self._thread.is_alive()


backup_service = BackupService()
