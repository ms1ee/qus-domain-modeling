"""Data backup, restore and periodic automatic backup."""
import datetime
import glob
import os
import sqlite3
import threading

from config.settings import BACKUP_INTERVAL_SECONDS, FILE_PATHS
from utils.database import DatabaseError, db_manager
from utils.logger import log_error, log_system_event


class BackupService:
    def __init__(self):
        self._stop_event = threading.Event()
        self._thread = None
        self._thread_lock = threading.Lock()

    def _copy_database(self, source_path, dest_path):
        src = dst = None
        try:
            src = sqlite3.connect(source_path, timeout=10)
            dst = sqlite3.connect(dest_path)
            src.backup(dst)
            return True
        except sqlite3.Error as exc:
            log_error("backup", f"{source_path} -> {dest_path}: {exc}")
            return False
        finally:
            for conn in (src, dst):
                if conn is not None:
                    conn.close()

    def create_backup(self):
        """Create library_backup_YYYYMMDD_HHMMSS.db in data/backup. Returns the path or None."""
        try:
            os.makedirs(FILE_PATHS["backup_dir"], exist_ok=True)
        except OSError as exc:
            log_error("create_backup", str(exc))
            return None
        stamp = datetime.datetime.now().strftime("%Y%m%d_%H%M%S")
        dest = os.path.join(FILE_PATHS["backup_dir"], f"library_backup_{stamp}.db")
        with db_manager.write_lock:
            ok = self._copy_database(db_manager.db_path, dest)
        if not ok:
            try:
                if os.path.exists(dest):
                    os.remove(dest)
            except OSError:
                pass
            return None
        log_system_event("BACKUP", f"backup created: {dest}")
        return dest

    @staticmethod
    def _is_valid_library_db(path):
        conn = None
        try:
            conn = sqlite3.connect(path, timeout=5)
            row = conn.execute("SELECT name FROM sqlite_master WHERE type = 'table' AND name = 'user'").fetchone()
            return row is not None
        except sqlite3.Error:
            return False
        finally:
            if conn is not None:
                conn.close()

    def restore_backup(self, backup_path):
        """Replace the live database with a backup file. Returns (bool, message)."""
        if not backup_path or not os.path.isfile(backup_path):
            return False, "Backup file not found."
        if not self._is_valid_library_db(backup_path):
            return False, "The selected file is not a valid library database backup."
        safety = self.create_backup()
        with db_manager.write_lock:
            db_manager.close_all()
            if not self._copy_database(backup_path, db_manager.db_path):
                return False, "Restore failed. The current database may be unchanged; see logs/system.log."
            try:
                db_manager.initialize_schema()
            except DatabaseError as exc:
                return False, f"Restore copied the file but schema check failed: {exc}"
        log_system_event("RESTORE", f"database restored from {backup_path}")
        note = f" Safety backup created: {safety}" if safety else " (Safety backup could not be created.)"
        return True, f"Database restored from {os.path.basename(backup_path)}.{note}"

    def list_backups(self):
        """Return backup file paths, newest first."""
        pattern = os.path.join(FILE_PATHS["backup_dir"], "library_backup_*.db")
        try:
            return sorted(glob.glob(pattern), reverse=True)
        except OSError:
            return []

    def start_periodic_backup(self, interval_seconds=BACKUP_INTERVAL_SECONDS):
        """Start a daemon thread that creates a backup every interval. Returns False if already running."""
        with self._thread_lock:
            if self._thread is not None and self._thread.is_alive():
                return False
            self._stop_event.clear()
            self._thread = threading.Thread(target=self._loop, args=(interval_seconds,),
                                            name="periodic-backup", daemon=True)
            self._thread.start()
        log_system_event("BACKUP_SCHEDULE", f"periodic backup every {interval_seconds} seconds")
        return True

    def _loop(self, interval_seconds):
        while not self._stop_event.wait(interval_seconds):
            try:
                self.create_backup()
            except Exception as exc:  # Keep the scheduler alive.
                log_error("periodic_backup", repr(exc))

    def stop_periodic_backup(self):
        self._stop_event.set()


backup_service = BackupService()
