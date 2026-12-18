"""Database backup, recovery and periodic automatic backup service."""
import glob
import os
import sqlite3
import threading
from datetime import datetime

from config.settings import AUTO_BACKUP_INTERVAL_SECONDS, FILE_PATHS
from services.auth_service import auth_service
from utils.database import db_manager, init_database
from utils.logger import log_error, log_operation, log_system_event

SQLITE_HEADER = b"SQLite format 3\x00"


class BackupService:
    def __init__(self):
        self._lock = threading.Lock()
        self._timer = None
        self._running = False
        self._interval = AUTO_BACKUP_INTERVAL_SECONDS

    @staticmethod
    def _copy_database(src_path, dst_path):
        src = sqlite3.connect(src_path, timeout=10)
        dst = None
        try:
            dst = sqlite3.connect(dst_path)
            src.backup(dst)
        finally:
            if dst is not None:
                dst.close()
            src.close()

    def create_backup(self):
        """Create a backup file in data/backup. Returns the file path or None."""
        try:
            os.makedirs(FILE_PATHS["backup_dir"], exist_ok=True)
            stamp = datetime.now().strftime("%Y%m%d_%H%M%S")
            dst_path = os.path.join(FILE_PATHS["backup_dir"], f"library_backup_{stamp}.db")
            self._copy_database(db_manager.db_path, dst_path)
        except (OSError, sqlite3.Error) as exc:
            log_error("backup", str(exc))
            return None
        log_operation("BACKUP", auth_service.actor_id(), f"Backup created: {dst_path}")
        return dst_path

    def list_backups(self):
        """Return sorted paths of backup files in data/backup."""
        pattern = os.path.join(FILE_PATHS["backup_dir"], "library_backup_*.db")
        try:
            return sorted(glob.glob(pattern))
        except OSError:
            return []

    def restore_backup(self, backup_path):
        """Restore the database from a backup file. Returns True on success."""
        if not backup_path or not os.path.isfile(backup_path):
            log_error("restore", f"Backup file not found: {backup_path}")
            return False
        try:
            with open(backup_path, "rb") as handle:
                header = handle.read(16)
        except OSError as exc:
            log_error("restore", str(exc))
            return False
        if header != SQLITE_HEADER:
            log_error("restore", f"Not a valid SQLite backup: {backup_path}")
            return False
        try:
            check = sqlite3.connect(backup_path, timeout=5)
            try:
                result = check.execute("PRAGMA integrity_check").fetchone()
            finally:
                check.close()
            if not result or result[0] != "ok":
                log_error("restore", f"Integrity check failed for {backup_path}")
                return False
        except sqlite3.Error as exc:
            log_error("restore", str(exc))
            return False

        self.create_backup()  # safety snapshot of the current data
        db_manager.close_all()
        try:
            self._copy_database(backup_path, db_manager.db_path)
        except (OSError, sqlite3.Error) as exc:
            log_error("restore", str(exc))
            return False
        init_database(verbose=False)
        log_system_event("RESTORE", f"Database restored from {backup_path}")
        return True

    # ----- periodic automatic backup -----
    def start_periodic_backup(self, interval_seconds=None):
        """Start automatic backups at a fixed interval. Returns False if already running."""
        with self._lock:
            if self._running:
                return False
            self._interval = interval_seconds or AUTO_BACKUP_INTERVAL_SECONDS
            self._running = True
            self._schedule()
        log_system_event("AUTO_BACKUP", f"Periodic backup started every {self._interval} seconds")
        return True

    def _schedule(self):
        self._timer = threading.Timer(self._interval, self._on_timer)
        self._timer.daemon = True
        self._timer.start()

    def _on_timer(self):
        try:
            self.create_backup()
        except Exception as exc:  # keep the scheduler alive
            log_error("auto_backup", str(exc))
        with self._lock:
            if self._running:
                self._schedule()

    def stop_periodic_backup(self):
        with self._lock:
            self._running = False
            if self._timer is not None:
                self._timer.cancel()
                self._timer = None

    def is_periodic_running(self):
        return self._running


backup_service = BackupService()
