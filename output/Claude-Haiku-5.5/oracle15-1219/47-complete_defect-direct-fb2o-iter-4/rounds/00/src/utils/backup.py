"""Database backup, restore and periodic automatic backups (data/backup)."""
import glob
import os
import sqlite3
import threading
from datetime import datetime

from config.settings import BACKUP_INTERVAL_SECONDS, FILE_PATHS
from utils.database import db_manager
from utils.logger import log_error, log_system_event

SQLITE_HEADER = b"SQLite format 3\x00"


class BackupManager:
    def __init__(self):
        self._stop_event = threading.Event()
        self._thread = None

    @staticmethod
    def _copy_db(source, destination):
        src_conn = sqlite3.connect(source, timeout=10)
        try:
            dst_conn = sqlite3.connect(destination, timeout=10)
            try:
                src_conn.backup(dst_conn)
            finally:
                dst_conn.close()
        finally:
            src_conn.close()

    @staticmethod
    def _is_sqlite_file(path):
        try:
            with open(path, "rb") as handle:
                return handle.read(16) == SQLITE_HEADER
        except OSError:
            return False

    def backup_database(self):
        """Create a backup file in data/backup. Returns the path, or None on failure."""
        source = db_manager.db_path
        backup_dir = FILE_PATHS["backup_dir"]
        destination = os.path.join(
            backup_dir, f"library_backup_{datetime.now():%Y%m%d_%H%M%S}.db"
        )
        try:
            os.makedirs(backup_dir, exist_ok=True)
            if not os.path.isfile(source):
                raise FileNotFoundError(f"database file not found: {source}")
            self._copy_db(source, destination)
        except (OSError, sqlite3.Error) as exc:
            log_error("BACKUP", str(exc))
            print(f"Backup failed: {exc}")
            return None
        log_system_event("BACKUP", f"backup created: {destination}")
        return destination

    def restore_database(self, backup_path):
        """Restore the database from a backup file. Returns True on success, False otherwise."""
        if not backup_path or not os.path.isfile(backup_path):
            print("Backup file not found.")
            return False
        if not self._is_sqlite_file(backup_path):
            print("The selected file is not a valid SQLite backup.")
            return False
        try:
            safety_copy = self.backup_database()
            if safety_copy:
                print(f"Safety backup of current data created: {os.path.basename(safety_copy)}")
            db_manager.close_all()
            self._copy_db(backup_path, db_manager.db_path)
        except (OSError, sqlite3.Error) as exc:
            log_error("RESTORE", str(exc))
            print(f"Restore failed: {exc}")
            return False
        log_system_event("RESTORE", f"database restored from {backup_path}")
        return True

    def list_backups(self):
        pattern = os.path.join(FILE_PATHS["backup_dir"], "library_backup_*.db")
        try:
            return sorted(glob.glob(pattern))
        except OSError:
            return []

    def start_auto_backup(self, interval=BACKUP_INTERVAL_SECONDS):
        """Start a daemon thread that backs up the database periodically."""
        if self._thread is not None and self._thread.is_alive():
            return
        self._stop_event.clear()

        def loop():
            while not self._stop_event.wait(interval):
                self.backup_database()

        self._thread = threading.Thread(target=loop, name="auto-backup", daemon=True)
        self._thread.start()
        log_system_event("AUTO_BACKUP", f"periodic backup every {interval} seconds")

    def stop_auto_backup(self):
        self._stop_event.set()


backup_manager = BackupManager()
