"""Database backup, restore and periodic automatic backup."""
import datetime
import glob
import os
import shutil
import sqlite3
import threading

from config.settings import BACKUP_DIR, BACKUP_INTERVAL_HOURS
from services.auth_service import auth_service
from utils.database import DatabaseError, db_manager, ensure_tables
from utils.logger import log_error, log_operation, log_system_event


class BackupService:
    """Creates and restores library_backup_*.db files in data/backup."""

    def __init__(self):
        self._lock = threading.Lock()
        self._stop_event = None
        self._thread = None

    def backup_database(self):
        """Create a consistent backup copy. Returns the backup path or None."""
        try:
            os.makedirs(BACKUP_DIR, exist_ok=True)
            stamp = datetime.datetime.now().strftime("%Y%m%d_%H%M%S_%f")
            path = os.path.join(BACKUP_DIR, f"library_backup_{stamp}.db")
            source = sqlite3.connect(db_manager.db_path)
            try:
                target = sqlite3.connect(path)
                try:
                    source.backup(target)
                finally:
                    target.close()
            finally:
                source.close()
            log_system_event("BACKUP_CREATED", path)
            return path
        except (OSError, sqlite3.Error) as exc:
            log_error("backup_database", str(exc))
            return None

    @staticmethod
    def _is_valid_sqlite(path):
        try:
            conn = sqlite3.connect(path)
            try:
                result = conn.execute("PRAGMA integrity_check").fetchone()[0]
            finally:
                conn.close()
            return result == "ok"
        except sqlite3.Error as exc:
            log_error("validate_backup", f"{path}: {exc}")
            return False

    def restore_database(self, backup_path):
        """Replace the live database with a backup file. A safety backup is taken first."""
        if not backup_path or not os.path.isfile(backup_path):
            log_error("restore_database", f"Backup file not found: {backup_path}")
            return False
        try:
            if not self._is_valid_sqlite(backup_path):
                return False
            with self._lock:
                self.backup_database()
                db_manager.close_all()
                shutil.copy2(backup_path, db_manager.db_path)
            ensure_tables()
            user = auth_service.current_user
            log_operation("DATA_RESTORE", user.student_id if user else "system", f"Restored from {backup_path}")
            return True
        except (OSError, sqlite3.Error, DatabaseError) as exc:
            log_error("restore_database", str(exc))
            return False

    @staticmethod
    def list_backups():
        """Return backup files, newest first."""
        pattern = os.path.join(BACKUP_DIR, "library_backup_*.db")
        return sorted(glob.glob(pattern), reverse=True)

    def start_periodic_backup(self, interval_hours=BACKUP_INTERVAL_HOURS):
        """Start a daemon thread that creates a backup every interval_hours."""
        if self._thread is not None and self._thread.is_alive():
            return False
        stop = threading.Event()
        self._stop_event = stop
        interval = max(1.0, float(interval_hours)) * 3600.0

        def _loop():
            while not stop.wait(interval):
                self.backup_database()

        self._thread = threading.Thread(target=_loop, name="periodic-backup", daemon=True)
        self._thread.start()
        log_system_event("PERIODIC_BACKUP_STARTED", f"interval_hours={interval_hours}")
        return True

    def stop_periodic_backup(self):
        if self._stop_event is not None:
            self._stop_event.set()

    def is_periodic_backup_running(self):
        return self._thread is not None and self._thread.is_alive()


backup_service = BackupService()
