"""Data backup, recovery and periodic automatic backup."""

import glob
import os
import sqlite3
import threading
from datetime import datetime

from config.settings import BUSINESS_CONFIG, FILE_PATHS
from utils.database import db_manager
from utils.logger import log_error, log_system_event

SQLITE_HEADER = b"SQLite format 3\x00"


class BackupService:
    def __init__(self):
        self.backup_dir = FILE_PATHS["backup_dir"]

    @staticmethod
    def _copy_database(source_path, dest_path):
        src = sqlite3.connect(source_path, timeout=BUSINESS_CONFIG["db_busy_timeout_seconds"])
        dst = None
        try:
            dst = sqlite3.connect(dest_path)
            src.backup(dst)
        finally:
            if dst is not None:
                dst.close()
            src.close()

    @staticmethod
    def _is_sqlite_file(path):
        try:
            with open(path, "rb") as handle:
                return handle.read(len(SQLITE_HEADER)) == SQLITE_HEADER
        except OSError:
            return False

    def list_backups(self):
        """Backup files (library_backup_*.db), newest first."""
        pattern = os.path.join(self.backup_dir, "library_backup_*.db")
        return sorted(glob.glob(pattern), reverse=True)

    def _prune_old_backups(self):
        keep = BUSINESS_CONFIG["backup_keep_count"]
        for old in self.list_backups()[keep:]:
            try:
                os.remove(old)
            except OSError as exc:
                log_error("backup_prune", f"{old}: {exc}")

    def create_backup(self):
        """Create a timestamped backup of the database. Returns the file path or None."""
        try:
            os.makedirs(self.backup_dir, exist_ok=True)
            stamp = datetime.now().strftime("%Y%m%d_%H%M%S_%f")
            destination = os.path.join(self.backup_dir, f"library_backup_{stamp}.db")
            self._copy_database(db_manager.db_path, destination)
            self._prune_old_backups()
            log_system_event("BACKUP", f"created {destination}")
            return destination
        except (OSError, sqlite3.Error) as exc:
            log_error("backup", str(exc))
            return None

    def restore_backup(self, backup_path):
        """Restore the database from a backup file. Returns (success, message)."""
        if not backup_path or not os.path.isfile(backup_path):
            return False, "Backup file not found."
        if not self._is_sqlite_file(backup_path):
            return False, "The selected file is not a valid SQLite backup."
        safety = self.create_backup()
        try:
            db_manager.close_all()
            self._copy_database(backup_path, db_manager.db_path)
        except (OSError, sqlite3.Error) as exc:
            log_error("restore", str(exc))
            return False, "Restore failed. The current database may be unchanged; check the logs for details."
        finally:
            db_manager.close_all()
        log_system_event("RESTORE", f"restored from {backup_path}")
        saved = os.path.basename(safety) if safety else "not created"
        return True, (
            f"Database restored from {os.path.basename(backup_path)}.\n"
            f"  Previous state saved as: {saved}"
        )


class BackupScheduler:
    """Runs a backup immediately and then periodically in a background daemon thread."""

    def __init__(self, service):
        self._service = service
        self._stop_event = threading.Event()
        self._thread = None

    def is_running(self):
        return self._thread is not None and self._thread.is_alive()

    def start(self, interval=None):
        if self.is_running():
            return False
        seconds = interval or BUSINESS_CONFIG["backup_interval_seconds"]
        self._stop_event.clear()
        self._thread = threading.Thread(target=self._run, args=(seconds,), name="backup-scheduler", daemon=True)
        self._thread.start()
        return True

    def _run(self, seconds):
        self._service.create_backup()
        while not self._stop_event.wait(seconds):
            self._service.create_backup()

    def stop(self):
        self._stop_event.set()


backup_service = BackupService()
backup_scheduler = BackupScheduler(backup_service)
