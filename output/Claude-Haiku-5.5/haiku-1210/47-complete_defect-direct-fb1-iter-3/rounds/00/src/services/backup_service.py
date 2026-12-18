"""Database backup, restore and periodic automatic backup."""
import datetime
import glob
import os
import sqlite3
import threading

from config.settings import BACKUP_INTERVAL_HOURS, FILE_PATHS
from services.circulation_utils import current_actor
from utils.database import db_manager, init_database
from utils.logger import log_error, log_operation, log_system_event

SQLITE_HEADER = b"SQLite format 3\x00"


class BackupService:
    def __init__(self):
        self._stop_event = threading.Event()
        self._thread = None
        self._lock = threading.Lock()

    def _copy_database(self, src_path, dst_path):
        src = sqlite3.connect(src_path, timeout=10)
        try:
            dst = sqlite3.connect(dst_path)
            try:
                src.backup(dst)
            finally:
                dst.close()
        finally:
            src.close()

    def backup_database(self):
        """Create a timestamped backup in data/backup. Returns the file path or None."""
        try:
            backup_dir = FILE_PATHS["backup_dir"]
            os.makedirs(backup_dir, exist_ok=True)
            stamp = datetime.datetime.now().strftime("%Y%m%d_%H%M%S")
            dest = os.path.join(backup_dir, f"library_backup_{stamp}.db")
            self._copy_database(db_manager.db_path, dest)
        except (OSError, sqlite3.Error) as exc:
            log_error("BACKUP", str(exc))
            return None
        log_operation("BACKUP", current_actor(), f"Backup created: {dest}")
        return dest

    def list_backups(self):
        pattern = os.path.join(FILE_PATHS["backup_dir"], "library_backup_*.db")
        try:
            return sorted(glob.glob(pattern), reverse=True)
        except OSError as exc:
            log_error("BACKUP_LIST", str(exc))
            return []

    def restore_database(self, backup_path):
        """Restore the live database from a backup file. Returns True on success, False otherwise."""
        try:
            if not backup_path or not os.path.isfile(backup_path):
                log_error("RESTORE", f"Backup file not found: {backup_path}")
                return False
            with open(backup_path, "rb") as handle:
                header = handle.read(len(SQLITE_HEADER))
            if header != SQLITE_HEADER:
                log_error("RESTORE", f"Not a valid SQLite backup: {backup_path}")
                return False
            self.backup_database()  # safety snapshot of the current data
            self._copy_database(backup_path, db_manager.db_path)
            init_database(verbose=False)
        except (OSError, sqlite3.Error) as exc:
            log_error("RESTORE", str(exc))
            return False
        log_operation("RESTORE", current_actor(), f"Database restored from {backup_path}")
        return True

    def _loop(self, interval_seconds):
        while not self._stop_event.wait(interval_seconds):
            self.backup_database()

    def start_auto_backup(self, interval_hours=BACKUP_INTERVAL_HOURS):
        with self._lock:
            if self._thread is not None and self._thread.is_alive():
                return
            self._stop_event.clear()
            self._thread = threading.Thread(
                target=self._loop,
                args=(max(1, interval_hours) * 3600,),
                name="auto-backup",
                daemon=True,
            )
            self._thread.start()
        log_system_event("AUTO_BACKUP", f"Automatic backup scheduled every {interval_hours} hour(s)")

    def stop_auto_backup(self):
        self._stop_event.set()


backup_service = BackupService()
