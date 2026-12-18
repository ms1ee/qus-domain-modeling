"""Database backup, restore and periodic automatic backup."""
import os
import sqlite3
import threading
from datetime import datetime

from config.settings import BACKUP_INTERVAL_SECONDS, FILE_PATHS
from services.context import current_actor
from utils.database import db_manager
from utils.logger import log_error, log_operation, log_system_event

BACKUP_PREFIX = "library_backup_"
BACKUP_SUFFIX = ".db"
MAX_BACKUPS_KEPT = 14


class BackupService:
    def __init__(self):
        self._thread = None
        self._stop_event = threading.Event()

    @staticmethod
    def _copy_database(source_path, target_path):
        if not os.path.isfile(source_path):
            raise FileNotFoundError(f"Database file not found: {source_path}")
        source = sqlite3.connect(source_path, timeout=10)
        try:
            target = sqlite3.connect(target_path, timeout=10)
            try:
                source.backup(target)
            finally:
                target.close()
        finally:
            source.close()

    def backup_database(self):
        """Create a timestamped backup in data/backup and return its path (or None)."""
        try:
            os.makedirs(FILE_PATHS["backup_dir"], exist_ok=True)
            stamp = datetime.now().strftime("%Y%m%d_%H%M%S_%f")
            target = os.path.join(FILE_PATHS["backup_dir"], f"{BACKUP_PREFIX}{stamp}{BACKUP_SUFFIX}")
            self._copy_database(db_manager.db_path, target)
        except (OSError, sqlite3.Error) as exc:
            log_error("database backup", str(exc))
            return None
        log_system_event("database backup", f"created {target}")
        return target

    def restore_database(self, backup_path):
        """Restore the database from a backup file. A safety copy is made first."""
        if not backup_path or not os.path.isfile(backup_path):
            log_error("database restore", f"backup file not found: {backup_path}")
            return False
        try:
            safety_copy = self.backup_database()
            db_manager.close_all()
            self._copy_database(backup_path, db_manager.db_path)
            db_manager.create_tables()
        except (OSError, sqlite3.Error) as exc:
            log_error("database restore", f"{backup_path}: {exc}")
            return False
        log_operation("restore database", current_actor(),
                      f"restored from {backup_path}; safety copy {safety_copy}")
        return True

    def list_backups(self):
        directory = FILE_PATHS["backup_dir"]
        try:
            names = os.listdir(directory)
        except OSError:
            return []
        return sorted(os.path.join(directory, name) for name in names
                      if name.startswith(BACKUP_PREFIX) and name.endswith(BACKUP_SUFFIX))

    def _prune_backups(self):
        files = self.list_backups()
        for old_file in files[:-MAX_BACKUPS_KEPT]:
            try:
                os.remove(old_file)
            except OSError as exc:
                log_error("prune backups", f"{old_file}: {exc}")

    def _loop(self, interval_seconds):
        while True:
            self.backup_database()
            self._prune_backups()
            if self._stop_event.wait(interval_seconds):
                break

    def start_periodic_backup(self, interval_seconds=BACKUP_INTERVAL_SECONDS):
        if self.is_periodic_running():
            return False
        self._stop_event.clear()
        self._thread = threading.Thread(target=self._loop, args=(interval_seconds,),
                                        name="periodic-backup", daemon=True)
        self._thread.start()
        log_system_event("periodic backup", f"started, interval={interval_seconds}s")
        return True

    def stop_periodic_backup(self):
        self._stop_event.set()

    def is_periodic_running(self):
        return self._thread is not None and self._thread.is_alive()


backup_service = BackupService()
