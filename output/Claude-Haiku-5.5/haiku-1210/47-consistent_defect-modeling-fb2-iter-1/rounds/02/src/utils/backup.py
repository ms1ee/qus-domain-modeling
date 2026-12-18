"""Database backup, restore and periodic automatic backup."""
import datetime
import glob
import os
import sqlite3
import threading

from config.settings import BACKUP_INTERVAL_SECONDS, FILE_PATHS, ensure_directories
from utils.database import db_manager, init_database
from utils.logger import log_error, log_operation

BACKUP_GLOB = "library_backup_*.db"


class BackupManager:
    def __init__(self, backup_dir=None, interval_seconds=BACKUP_INTERVAL_SECONDS):
        self.backup_dir = backup_dir or FILE_PATHS["backup_dir"]
        self.interval_seconds = interval_seconds
        self._stop_event = threading.Event()
        self._thread = None

    def _copy_database(self, source_path, target_path):
        source = sqlite3.connect(source_path, timeout=10)
        try:
            target = sqlite3.connect(target_path)
            try:
                source.backup(target)
            finally:
                target.close()
        finally:
            source.close()

    def create_backup(self):
        """Create a consistent snapshot in data/backup. Returns the file path or None."""
        try:
            ensure_directories()
            os.makedirs(self.backup_dir, exist_ok=True)
            stamp = datetime.datetime.now().strftime("%Y%m%d_%H%M%S_%f")
            target = os.path.join(self.backup_dir, f"library_backup_{stamp}.db")
            self._copy_database(db_manager.db_path, target)
            log_operation("backup", "system", f"backup created: {target}")
            return target
        except (sqlite3.Error, OSError) as exc:
            log_error("backup", str(exc))
            return None

    def list_backups(self):
        try:
            return sorted(glob.glob(os.path.join(self.backup_dir, BACKUP_GLOB)))
        except OSError as exc:
            log_error("list_backups", str(exc))
            return []

    def restore_backup(self, backup_path):
        """Restore the database from a backup file. Returns True on success."""
        if not backup_path or not os.path.isfile(backup_path):
            log_error("restore", f"backup file not found: {backup_path}")
            return False
        try:
            check = sqlite3.connect(backup_path)
            try:
                tables = check.execute(
                    "SELECT name FROM sqlite_master WHERE type='table' AND name='user'"
                ).fetchall()
            finally:
                check.close()
            if not tables:
                log_error("restore", f"file is not a library backup: {backup_path}")
                return False
            self.create_backup()  # safety snapshot of the current data
            db_manager.close_all()
            self._copy_database(backup_path, db_manager.db_path)
            init_database()
            log_operation("restore", "system", f"database restored from {backup_path}")
            return True
        except (sqlite3.Error, OSError) as exc:
            log_error("restore", str(exc))
            return False

    def start_periodic_backup(self):
        """Start a daemon thread that backs up the database every interval."""
        if self._thread is not None and self._thread.is_alive():
            return
        self._stop_event.clear()
        self._thread = threading.Thread(target=self._run_periodic, name="periodic-backup", daemon=True)
        self._thread.start()

    def _run_periodic(self):
        while not self._stop_event.wait(self.interval_seconds):
            self.create_backup()

    def stop_periodic_backup(self):
        self._stop_event.set()


backup_manager = BackupManager()
