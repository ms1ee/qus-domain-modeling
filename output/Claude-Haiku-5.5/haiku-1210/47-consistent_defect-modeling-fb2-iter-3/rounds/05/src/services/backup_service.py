"""Database backup, restore and periodic automatic backup."""
import datetime
import glob
import os
import sqlite3
import threading

from config.settings import BACKUP_INTERVAL_HOURS, BACKUP_KEEP_COUNT, FILE_PATHS
from utils.database import db_manager, init_database
from utils.logger import log_error, log_operation, log_system_event

SQLITE_HEADER = b"SQLite format 3\x00"


class BackupService:
    """Creates library_backup_*.db snapshots in data/backup and restores them."""

    def __init__(self, backup_dir=None):
        self.backup_dir = backup_dir or FILE_PATHS["backup_dir"]
        self._stop_event = threading.Event()
        self._thread = None
        self._lock = threading.Lock()

    @staticmethod
    def _copy_database(source_path, dest_path):
        if not os.path.isfile(source_path):
            raise FileNotFoundError(f"Source database not found: {source_path}")
        src = sqlite3.connect(source_path)
        try:
            dst = sqlite3.connect(dest_path)
            try:
                src.backup(dst)
            finally:
                dst.close()
        finally:
            src.close()

    def backup_database(self):
        """Create a backup snapshot. Returns the backup path or None on failure."""
        try:
            os.makedirs(self.backup_dir, exist_ok=True)
            stamp = datetime.datetime.now().strftime("%Y%m%d_%H%M%S_%f")
            dest = os.path.join(self.backup_dir, f"library_backup_{stamp}.db")
            self._copy_database(db_manager.db_path, dest)
            self._prune_old_backups()
            log_system_event("backup", f"database backed up to {dest}")
            return dest
        except (OSError, sqlite3.Error) as exc:
            log_error("backup", str(exc))
            return None

    def list_backups(self):
        """Backup files, newest first."""
        pattern = os.path.join(self.backup_dir, "library_backup_*.db")
        return sorted(glob.glob(pattern), reverse=True)

    def _prune_old_backups(self):
        for old in self.list_backups()[BACKUP_KEEP_COUNT:]:
            try:
                os.remove(old)
            except OSError as exc:
                log_error("backup cleanup", str(exc))

    def restore_database(self, backup_path):
        """Replace the current database with a backup file. Returns True on success."""
        try:
            if not backup_path or not os.path.isfile(backup_path):
                raise FileNotFoundError(f"Backup file not found: {backup_path}")
            with open(backup_path, "rb") as fh:
                header = fh.read(16)
            if header != SQLITE_HEADER:
                log_error("restore", f"not a valid SQLite backup: {backup_path}")
                return False
            self.backup_database()  # safety snapshot of current data
            db_manager.reset_pool()
            self._copy_database(backup_path, db_manager.db_path)
            db_manager.reset_pool()
            init_database(verbose=False)
            log_operation("restore backup", "system", f"restored from {backup_path}")
            return True
        except (OSError, sqlite3.Error) as exc:
            log_error("restore", str(exc))
            return False

    def _run_periodic(self, interval_seconds):
        while not self._stop_event.is_set():
            self.backup_database()
            if self._stop_event.wait(interval_seconds):
                break

    def start_periodic_backup(self, interval_hours=BACKUP_INTERVAL_HOURS):
        """Start a daemon thread that backs up the database periodically."""
        with self._lock:
            if self._thread is not None and self._thread.is_alive():
                return
            self._stop_event.clear()
            self._thread = threading.Thread(
                target=self._run_periodic,
                args=(interval_hours * 3600,),
                name="periodic-backup",
                daemon=True,
            )
            self._thread.start()

    def stop_periodic_backup(self):
        self._stop_event.set()


backup_service = BackupService()
