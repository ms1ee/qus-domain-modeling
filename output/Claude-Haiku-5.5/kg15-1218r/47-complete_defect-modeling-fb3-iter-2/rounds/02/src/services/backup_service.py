"""Data backup and recovery service with periodic automatic backups."""
import os
import sqlite3
import threading
from datetime import datetime

from config.settings import AUTO_BACKUP_INTERVAL_HOURS, FILE_PATHS
from utils.database import db_manager, init_database
from utils.logger import log_error, log_system_event

BACKUP_PREFIX = "library_backup_"
BACKUP_SUFFIX = ".db"


def _mtime(path):
    try:
        return os.path.getmtime(path)
    except OSError:
        return 0.0


class BackupService:
    """Creates, lists and restores SQLite backups in data/backup."""

    def __init__(self):
        self._thread = None
        self._stop_event = None

    def backup_database(self, label="manual"):
        """Create a backup file. Returns its path, or None on failure."""
        try:
            os.makedirs(FILE_PATHS["backup_dir"], exist_ok=True)
            stamp = datetime.now().strftime("%Y%m%d_%H%M%S")
            path = os.path.join(FILE_PATHS["backup_dir"], f"{BACKUP_PREFIX}{label}_{stamp}{BACKUP_SUFFIX}")
            source = sqlite3.connect(db_manager.db_path)
            target = sqlite3.connect(path)
            try:
                source.backup(target)
            finally:
                target.close()
                source.close()
            log_system_event("BACKUP", f"{label} backup created: {path}")
            return path
        except (sqlite3.Error, OSError) as exc:
            log_error("BACKUP", str(exc))
            return None

    def list_backups(self):
        """Return backup file paths, newest first."""
        directory = FILE_PATHS["backup_dir"]
        try:
            files = [
                os.path.join(directory, name)
                for name in os.listdir(directory)
                if name.startswith(BACKUP_PREFIX) and name.endswith(BACKUP_SUFFIX)
            ]
        except OSError:
            return []
        return sorted(files, key=_mtime, reverse=True)

    def restore_database(self, backup_path):
        """Replace the live database with the given backup. Returns True on success."""
        if not backup_path or not os.path.isfile(backup_path):
            log_error("RESTORE", f"backup not found: {backup_path}")
            return False
        try:
            check = sqlite3.connect(backup_path)
            try:
                check.execute("SELECT COUNT(*) FROM sqlite_master").fetchone()
            finally:
                check.close()
        except sqlite3.Error as exc:
            log_error("RESTORE", f"invalid backup file: {exc}")
            return False

        if self.backup_database("pre_restore") is None:
            log_error("RESTORE", "pre-restore safety backup failed; restore cancelled")
            return False
        try:
            source = sqlite3.connect(backup_path)
            target = sqlite3.connect(db_manager.db_path)
            try:
                source.backup(target)
            finally:
                target.close()
                source.close()
        except (sqlite3.Error, OSError) as exc:
            log_error("RESTORE", str(exc))
            return False

        db_manager.reset_pool()
        init_database()
        log_system_event("RESTORE", f"database restored from {backup_path}")
        return True

    def start_auto_backup(self, interval_hours=AUTO_BACKUP_INTERVAL_HOURS):
        """Start a daemon thread that backs up the database periodically."""
        if self._thread is not None and self._thread.is_alive():
            return self._thread
        self._stop_event = threading.Event()
        interval_seconds = max(float(interval_hours), 0.001) * 3600

        def _worker():
            while not self._stop_event.wait(interval_seconds):
                self.backup_database("auto")

        self._thread = threading.Thread(target=_worker, name="auto-backup", daemon=True)
        self._thread.start()
        log_system_event("AUTO_BACKUP", f"scheduled every {interval_hours} hour(s)")
        return self._thread

    def stop_auto_backup(self):
        if self._stop_event is not None:
            self._stop_event.set()


backup_service = BackupService()
