"""Database backup, restore and periodic automatic backup."""
import glob
import os
import sqlite3
import threading
from datetime import datetime

from config.settings import BACKUP_INTERVAL_HOURS, FILE_PATHS
from utils.database import db_manager, DatabaseError
from utils.logger import get_session_user, log_error, log_operation, log_system_event


class BackupService:
    def __init__(self):
        self._stop_event = threading.Event()
        self._thread = None

    def _copy_database(self, source_path, target_path):
        src = dst = None
        try:
            src = sqlite3.connect(source_path)
            dst = sqlite3.connect(target_path)
            src.backup(dst)
            return True
        except (sqlite3.Error, OSError) as exc:
            log_error("backup_copy", f"{source_path} -> {target_path}: {exc}")
            return False
        finally:
            if dst is not None:
                dst.close()
            if src is not None:
                src.close()

    def backup_database(self):
        """Create library_backup_*.db in data/backup. Returns the path or None."""
        try:
            os.makedirs(FILE_PATHS["backup_dir"], exist_ok=True)
        except OSError as exc:
            log_error("backup", str(exc))
            return None
        stamp = datetime.now().strftime("%Y%m%d_%H%M%S")
        target = os.path.join(FILE_PATHS["backup_dir"], f"library_backup_{stamp}.db")
        if not self._copy_database(db_manager.db_path, target):
            return None
        log_operation("data_backup", get_session_user(), f"Backup created: {target}")
        return target

    def _is_valid_database(self, path):
        conn = None
        try:
            conn = sqlite3.connect(path)
            names = {row[0] for row in conn.execute(
                "SELECT name FROM sqlite_master WHERE type = 'table'").fetchall()}
            if not {"user", "book"} <= names:
                log_error("restore", f"File is not a library database: {path}")
                return False
            return True
        except sqlite3.Error as exc:
            log_error("restore", f"Invalid database file {path}: {exc}")
            return False
        finally:
            if conn is not None:
                conn.close()

    def restore_database(self, backup_file):
        """Restore the live database from backup_file. Returns True on success."""
        if not backup_file or not os.path.isfile(backup_file):
            log_error("restore", f"Backup file not found: {backup_file}")
            return False
        if not self._is_valid_database(backup_file):
            return False
        safety = self.backup_database()
        if safety is None:
            log_error("restore", "Safety backup failed; restore aborted")
            return False
        db_manager.reset_pool()
        if not self._copy_database(backup_file, db_manager.db_path):
            return False
        try:
            db_manager.create_schema()
        except DatabaseError:
            return False
        log_operation("data_restore", get_session_user(),
                      f"Restored from {backup_file} (safety copy: {safety})")
        return True

    def list_backups(self):
        pattern = os.path.join(FILE_PATHS["backup_dir"], "library_backup_*.db")
        try:
            return sorted(glob.glob(pattern))
        except OSError:
            return []

    def _periodic_loop(self, interval_seconds):
        while not self._stop_event.wait(interval_seconds):
            self.backup_database()

    def start_periodic_backup(self, interval_hours=BACKUP_INTERVAL_HOURS):
        """Start a background daemon that backs up the database periodically."""
        if self._thread is not None and self._thread.is_alive():
            return False
        self._stop_event.clear()
        self._thread = threading.Thread(
            target=self._periodic_loop,
            args=(interval_hours * 3600,),
            name="periodic-backup",
            daemon=True,
        )
        self._thread.start()
        log_system_event("periodic_backup", f"Started, interval {interval_hours} hours")
        return True

    def stop_periodic_backup(self):
        self._stop_event.set()


backup_service = BackupService()
