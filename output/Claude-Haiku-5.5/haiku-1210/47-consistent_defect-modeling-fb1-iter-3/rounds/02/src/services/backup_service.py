"""Database backup, recovery and periodic automatic backups."""
import datetime
import glob
import os
import sqlite3
import threading

from config.settings import BACKUP_INTERVAL_SECONDS, DB_TIMEOUT_SECONDS, FILE_PATHS, ensure_directories
from utils.database import db_manager, init_database
from utils.logger import log_error, log_operation, log_system_event


class BackupService:

    def __init__(self):
        self._stop_event = threading.Event()
        self._thread = None
        self._lock = threading.Lock()

    @staticmethod
    def _copy_database(src_path, dest_path):
        src = sqlite3.connect(src_path, timeout=DB_TIMEOUT_SECONDS)
        try:
            dst = sqlite3.connect(dest_path)
            try:
                src.backup(dst)
            finally:
                dst.close()
        finally:
            src.close()

    def backup_database(self):
        """Create library_backup_YYYYMMDD_HHMMSS.db in data/backup. Returns the path or None."""
        ensure_directories()
        stamp = datetime.datetime.now().strftime("%Y%m%d_%H%M%S")
        dest = os.path.join(FILE_PATHS["backup_dir"], f"library_backup_{stamp}.db")
        try:
            self._copy_database(db_manager.db_path, dest)
        except (sqlite3.Error, OSError) as exc:
            log_error("BACKUP", str(exc))
            print(f"Backup failed: {exc}")
            return None
        log_operation("BACKUP", "system", f"backup created: {dest}")
        return dest

    @staticmethod
    def _is_valid_backup(path):
        try:
            conn = sqlite3.connect(path)
            try:
                names = {row[0] for row in conn.execute("SELECT name FROM sqlite_master WHERE type = 'table'")}
            finally:
                conn.close()
            return "user" in names and "book" in names
        except sqlite3.Error:
            return False

    def restore_database(self, backup_path):
        """Replace the current database with a backup file. A safety backup is made first."""
        if not backup_path or not os.path.isfile(backup_path):
            print("Backup file not found.")
            log_error("RESTORE", f"backup not found: {backup_path}")
            return False
        if not self._is_valid_backup(backup_path):
            print("The selected file is not a valid library backup.")
            log_error("RESTORE", f"invalid backup file: {backup_path}")
            return False
        if self.backup_database() is None:
            print("Could not create a safety backup; restore aborted.")
            return False
        try:
            db_manager.reset_pool()
            self._copy_database(backup_path, db_manager.db_path)
        except (sqlite3.Error, OSError) as exc:
            log_error("RESTORE", str(exc))
            print(f"Restore failed: {exc}")
            return False
        init_database()
        log_operation("RESTORE", "system", f"database restored from {backup_path}")
        return True

    @staticmethod
    def list_backups():
        pattern = os.path.join(FILE_PATHS["backup_dir"], "library_backup_*.db")
        return sorted(glob.glob(pattern))

    def start_auto_backup(self, interval_seconds=BACKUP_INTERVAL_SECONDS):
        """Start a daemon thread that creates a backup every interval_seconds."""
        with self._lock:
            if self._thread is not None and self._thread.is_alive():
                return
            self._stop_event.clear()
            self._thread = threading.Thread(target=self._run_periodic, args=(interval_seconds,),
                                            name="auto-backup", daemon=True)
            self._thread.start()
        log_system_event("AUTO_BACKUP", f"periodic backup every {interval_seconds} seconds")

    def _run_periodic(self, interval_seconds):
        while not self._stop_event.wait(interval_seconds):
            self.backup_database()

    def stop_auto_backup(self):
        self._stop_event.set()


backup_service = BackupService()
