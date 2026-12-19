"""Data backup, restore and periodic automatic backup for the SQLite database."""
import os
import sqlite3
import threading
import time

from config.settings import AUTO_BACKUP_INTERVAL_HOURS, BACKUP_DIR, BACKUP_RETENTION
from utils.database import db_manager, init_database
from utils.logger import log_error, log_operation


class BackupManager:
    PREFIX = "library_backup_"

    def __init__(self):
        self._thread = None
        self._stop_event = threading.Event()
        self.last_backup = None

    def backup_database(self):
        """Create a consistent snapshot of the database. Returns the backup path or None."""
        try:
            os.makedirs(BACKUP_DIR, exist_ok=True)
            stamp = time.strftime("%Y%m%d_%H%M%S")
            target = os.path.join(BACKUP_DIR, f"{self.PREFIX}{stamp}.db")
            source = sqlite3.connect(db_manager.db_path)
            destination = sqlite3.connect(target)
            try:
                source.backup(destination)
            finally:
                destination.close()
                source.close()
            self.last_backup = target
            self._prune()
            log_operation("backup", "system", target)
            return target
        except (OSError, sqlite3.Error) as exc:
            log_error("backup", str(exc))
            print(f"Backup failed: {exc}")
            return None

    def list_backups(self):
        """Return the sorted list of backup file paths."""
        try:
            if not os.path.isdir(BACKUP_DIR):
                return []
            names = sorted(
                n for n in os.listdir(BACKUP_DIR)
                if n.startswith(self.PREFIX) and n.endswith(".db")
            )
            return [os.path.join(BACKUP_DIR, n) for n in names]
        except OSError as exc:
            log_error("list_backups", str(exc))
            return []

    def _prune(self):
        backups = self.list_backups()
        for old in backups[:-BACKUP_RETENTION] if BACKUP_RETENTION > 0 else []:
            try:
                os.remove(old)
            except OSError as exc:
                log_error("prune_backup", str(exc))

    def restore_database(self, backup_path):
        """Restore the database from a backup file. Returns True on success, False otherwise."""
        try:
            if not backup_path or not os.path.isfile(backup_path):
                print("Backup file not found.")
                return False
            check = sqlite3.connect(backup_path)
            try:
                integrity = check.execute("PRAGMA quick_check").fetchone()
                has_user = check.execute(
                    "SELECT name FROM sqlite_master WHERE type='table' AND name='user'"
                ).fetchall()
            finally:
                check.close()
            if not integrity or integrity[0] != "ok" or not has_user:
                print("The selected file is not a valid library backup.")
                return False

            safety_copy = self.backup_database()
            if safety_copy:
                print(f"Current data saved to {safety_copy} before restoring.")
            db_manager.close_all()
            source = sqlite3.connect(backup_path)
            destination = sqlite3.connect(db_manager.db_path)
            try:
                source.backup(destination)
            finally:
                destination.close()
                source.close()
            init_database()
            log_operation("restore", "admin", backup_path)
            return True
        except (OSError, sqlite3.Error) as exc:
            log_error("restore", str(exc))
            print(f"Restore failed: {exc}")
            return False

    def start_auto_backup(self, interval_hours=AUTO_BACKUP_INTERVAL_HOURS):
        """Start a daemon thread that backs up the database periodically."""
        if self._thread is not None and self._thread.is_alive():
            return False
        self._stop_event.clear()
        interval = max(60.0, interval_hours * 3600.0)

        def loop():
            while not self._stop_event.wait(interval):
                self.backup_database()

        self._thread = threading.Thread(target=loop, name="auto-backup", daemon=True)
        self._thread.start()
        log_operation("auto_backup", "system", f"every {interval_hours} hour(s)")
        return True

    def stop_auto_backup(self):
        self._stop_event.set()


backup_manager = BackupManager()
