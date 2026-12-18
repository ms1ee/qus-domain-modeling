"""Database backup, restore, and periodic automatic backups."""
import glob
import os
import shutil
import sqlite3
import threading
from datetime import datetime

from config.settings import AUTO_BACKUP_INTERVAL_SECONDS, FILE_PATHS
from utils.database import db_manager, init_database
from utils.logger import log_error, log_operation


class BackupManager:
    """Creates and restores library_backup_*.db files in data/backup."""

    BACKUP_GLOB = "library_backup_*.db"

    def __init__(self):
        self._stop_event = threading.Event()
        self._thread = None
        self._lock = threading.Lock()

    def _backup_dir(self):
        os.makedirs(FILE_PATHS["backup_dir"], exist_ok=True)
        return FILE_PATHS["backup_dir"]

    def create_backup(self):
        """Create a consistent copy of the database. Returns the backup path or None."""
        try:
            directory = self._backup_dir()
            stamp = datetime.now().strftime("%Y%m%d_%H%M%S")
            dest = os.path.join(directory, f"library_backup_{stamp}.db")
            counter = 1
            while os.path.exists(dest):
                dest = os.path.join(directory, f"library_backup_{stamp}_{counter}.db")
                counter += 1
            source = sqlite3.connect(db_manager.db_path)
            target = sqlite3.connect(dest)
            try:
                source.backup(target)
            finally:
                target.close()
                source.close()
            log_operation("BACKUP", None, f"created {dest}")
            return dest
        except (OSError, sqlite3.Error) as exc:
            log_error("BACKUP", str(exc))
            return None

    def list_backups(self):
        """Return backup file paths sorted newest first."""
        try:
            files = glob.glob(os.path.join(FILE_PATHS["backup_dir"], self.BACKUP_GLOB))
        except OSError as exc:
            log_error("BACKUP_LIST", str(exc))
            return []
        return sorted(files, reverse=True)

    @staticmethod
    def _verify_sqlite(path):
        conn = sqlite3.connect(path)
        try:
            result = conn.execute("PRAGMA quick_check").fetchone()
        finally:
            conn.close()
        if not result or result[0] != "ok":
            raise sqlite3.DatabaseError("backup file failed integrity check")

    def restore_backup(self, backup_path):
        """Replace the current database with the backup. Returns True on success."""
        try:
            if not os.path.isfile(backup_path):
                raise FileNotFoundError(f"backup not found: {backup_path}")
            self._verify_sqlite(backup_path)
            self.create_backup()  # safety copy of the current database
            db_manager.close_all()
            shutil.copyfile(backup_path, db_manager.db_path)
            db_manager.close_all()
            init_database()
            log_operation("RESTORE", None, f"restored from {backup_path}")
            return True
        except FileNotFoundError as exc:
            log_error("RESTORE", str(exc))
        except PermissionError as exc:
            log_error("RESTORE", f"permission denied: {exc}")
        except (OSError, sqlite3.Error) as exc:
            log_error("RESTORE", str(exc))
        return False

    def start_periodic_backup(self, interval=AUTO_BACKUP_INTERVAL_SECONDS):
        """Start a daemon thread that creates a backup every interval seconds."""
        with self._lock:
            if self._thread is not None and self._thread.is_alive():
                return
            self._stop_event.clear()
            self._thread = threading.Thread(target=self._loop, args=(interval,),
                                            daemon=True, name="auto-backup")
            self._thread.start()

    def _loop(self, interval):
        while not self._stop_event.wait(interval):
            self.create_backup()

    def stop_periodic_backup(self):
        self._stop_event.set()


backup_manager = BackupManager()
