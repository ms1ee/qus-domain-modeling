"""Database backup, restore and periodic automatic backup."""
import os
import sqlite3
import threading
from datetime import datetime

from config.settings import BACKUP_INTERVAL_SECONDS, DB_TIMEOUT, FILE_PATHS
from utils.database import db_manager
from utils.logger import log_error, log_operation, log_system_event

REQUIRED_TABLES = {"user", "book", "user_book"}


class BackupService:
    """Creates library_backup_*.db files in data/backup and restores them."""

    def __init__(self):
        self._stop_event = threading.Event()
        self._thread = None
        self._interval = BACKUP_INTERVAL_SECONDS

    def create_backup(self):
        """Copy the live database to data/backup. Returns the file path or None."""
        try:
            os.makedirs(FILE_PATHS["backup_dir"], exist_ok=True)
            stamp = datetime.now().strftime("%Y%m%d_%H%M%S_%f")
            destination = os.path.join(FILE_PATHS["backup_dir"], f"library_backup_{stamp}.db")
            with db_manager.write_lock:
                source = sqlite3.connect(db_manager.db_path, timeout=DB_TIMEOUT)
                target = sqlite3.connect(destination)
                try:
                    source.backup(target)
                finally:
                    target.close()
                    source.close()
            log_operation("BACKUP", "system", f"Backup created: {destination}")
            return destination
        except (OSError, sqlite3.Error) as exc:
            log_error("BACKUP", str(exc))
            return None

    def list_backups(self):
        folder = FILE_PATHS["backup_dir"]
        try:
            names = os.listdir(folder)
        except FileNotFoundError:
            return []
        except OSError as exc:
            log_error("BACKUP_LIST", str(exc))
            return []
        files = [
            os.path.join(folder, name)
            for name in names
            if name.startswith("library_backup_") and name.endswith((".db", ".sql"))
        ]
        return sorted(files, reverse=True)

    def restore_backup(self, backup_path):
        """Replace the live database with the given backup. A safety backup is made first."""
        if not backup_path or not os.path.isfile(backup_path):
            return False, "Backup file not found."
        try:
            check = sqlite3.connect(backup_path, timeout=DB_TIMEOUT)
            try:
                tables = {row[0] for row in check.execute(
                    "SELECT name FROM sqlite_master WHERE type = 'table'").fetchall()}
            finally:
                check.close()
            if not REQUIRED_TABLES.issubset(tables):
                return False, "The selected file is not a valid library backup."
        except (sqlite3.Error, OSError) as exc:
            log_error("RESTORE_CHECK", str(exc))
            return False, f"Cannot read the backup file: {exc}"

        safety = self.create_backup()
        try:
            with db_manager.write_lock:
                db_manager.reset_pool()
                source = sqlite3.connect(backup_path, timeout=DB_TIMEOUT)
                target = sqlite3.connect(db_manager.db_path, timeout=DB_TIMEOUT)
                try:
                    source.backup(target)
                finally:
                    target.close()
                    source.close()
        except (sqlite3.Error, OSError) as exc:
            log_error("RESTORE", str(exc))
            return False, f"Restore failed: {exc}"
        log_operation("RESTORE", "system", f"Restored database from {backup_path}")
        return True, f"Database restored from '{os.path.basename(backup_path)}'. Safety copy: {safety or 'not created'}."

    def start_auto_backup(self, interval=BACKUP_INTERVAL_SECONDS):
        if self._thread is not None and self._thread.is_alive():
            return False
        self._interval = interval
        self._stop_event.clear()
        self._thread = threading.Thread(target=self._loop, name="auto-backup", daemon=True)
        self._thread.start()
        log_system_event("AUTO_BACKUP", f"Automatic backup started (every {interval} seconds)")
        return True

    def _loop(self):
        while not self._stop_event.wait(self._interval):
            self.create_backup()

    def stop_auto_backup(self):
        self._stop_event.set()

    def auto_backup_running(self):
        return self._thread is not None and self._thread.is_alive()


backup_service = BackupService()
