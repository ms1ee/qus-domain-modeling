"""Data backup, recovery and periodic automatic backups."""
import datetime
import glob
import os
import shutil
import sqlite3
import threading

from config.settings import AUTO_BACKUP_INTERVAL_SECONDS, FILE_PATHS
from utils.database import db_manager, init_database
from utils.logger import log_error, log_operation, log_system_event

SQLITE_HEADER = b"SQLite format 3\x00"


class BackupService:
    """Creates and restores SQLite database backups in data/backup."""

    def __init__(self, backup_dir=None):
        self.backup_dir = backup_dir or FILE_PATHS["backup_dir"]

    def backup_database(self):
        """Copy the live database to library_backup_<timestamp>.db. Returns the path or None."""
        try:
            os.makedirs(self.backup_dir, exist_ok=True)
            stamp = datetime.datetime.now().strftime("%Y%m%d_%H%M%S")
            path = os.path.join(self.backup_dir, f"library_backup_{stamp}.db")
            source = sqlite3.connect(db_manager.db_path)
            try:
                destination = sqlite3.connect(path)
                try:
                    source.backup(destination)
                finally:
                    destination.close()
            finally:
                source.close()
            log_operation("backup", None, f"database backed up to {path}")
            return path
        except (sqlite3.Error, OSError) as exc:
            log_error("backup_database", str(exc))
            return None

    def list_backups(self):
        pattern = os.path.join(self.backup_dir, "library_backup_*.db")
        return sorted(glob.glob(pattern))

    def restore_database(self, backup_path):
        """Restore the database from a backup file. A safety backup of the current data is made first."""
        path = (backup_path or "").strip().strip('"')
        try:
            if not os.path.isfile(path):
                return False, "Backup file not found."
            with open(path, "rb") as handle:
                header = handle.read(len(SQLITE_HEADER))
            if header != SQLITE_HEADER:
                return False, "The selected file is not a valid SQLite backup."
            safety = self.backup_database()
            db_manager.close_all()
            shutil.copyfile(path, db_manager.db_path)
            init_database(verbose=False)
        except (FileNotFoundError, PermissionError, OSError) as exc:
            log_error("restore_database", str(exc))
            return False, "Restore failed: the file could not be read or the database could not be replaced."
        log_operation("restore", None, f"database restored from {path}")
        note = f" Safety copy saved to {safety}." if safety else ""
        return True, f"Database restored from '{os.path.basename(path)}'.{note}"


class AutoBackupScheduler:
    """Runs backups periodically in a daemon thread."""

    def __init__(self, interval_seconds=AUTO_BACKUP_INTERVAL_SECONDS):
        self.interval_seconds = interval_seconds
        self._stop_event = threading.Event()
        self._thread = None

    def _run(self):
        while not self._stop_event.wait(self.interval_seconds):
            try:
                backup_service.backup_database()
            except Exception as exc:
                log_error("auto_backup", repr(exc))

    def start(self):
        if self.is_running():
            return
        self._stop_event.clear()
        self._thread = threading.Thread(target=self._run, name="auto-backup", daemon=True)
        self._thread.start()
        log_system_event("auto_backup", f"scheduler started, interval={self.interval_seconds}s")

    def stop(self):
        self._stop_event.set()
        if self._thread is not None:
            self._thread.join(timeout=1)
            self._thread = None

    def is_running(self):
        return self._thread is not None and self._thread.is_alive()


backup_service = BackupService()
auto_backup_scheduler = AutoBackupScheduler()
