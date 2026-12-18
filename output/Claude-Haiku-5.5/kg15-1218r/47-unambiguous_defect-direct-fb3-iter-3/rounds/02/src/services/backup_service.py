"""Database backup, restore and periodic automatic backups."""
import glob
import os
import sqlite3
import threading
from datetime import datetime

from config.settings import BACKUP_INTERVAL_SECONDS, FILE_PATHS
from utils.database import db_manager, DatabaseError
from utils.logger import log_error, log_system_event


class BackupService:
    """Creates library_backup_*.db snapshots in data/backup and restores them."""

    def __init__(self):
        self._stop_event = threading.Event()
        self._thread = None

    @staticmethod
    def _copy_database(source_path, target_path):
        directory = os.path.dirname(os.path.abspath(target_path))
        os.makedirs(directory, exist_ok=True)
        source = sqlite3.connect(source_path)
        target = sqlite3.connect(target_path)
        try:
            source.backup(target)
        finally:
            target.close()
            source.close()

    def backup_database(self):
        """Create a timestamped backup. Returns the backup path, or None on failure."""
        try:
            os.makedirs(FILE_PATHS["backup_dir"], exist_ok=True)
            stamp = datetime.now().strftime("%Y%m%d_%H%M%S_%f")
            target = os.path.join(FILE_PATHS["backup_dir"], f"library_backup_{stamp}.db")
            self._copy_database(db_manager.db_path, target)
            log_system_event("BACKUP", f"Database backed up to {target}")
            return target
        except (OSError, sqlite3.Error) as exc:
            log_error("backup_database", str(exc))
            return None

    @staticmethod
    def _verify_backup(path):
        conn = sqlite3.connect(path)
        try:
            conn.execute("SELECT name FROM sqlite_master LIMIT 1").fetchall()
        finally:
            conn.close()

    def restore_database(self, backup_path):
        """Restore the database from a backup file. The current database is backed up first."""
        if not backup_path or not os.path.isfile(backup_path):
            log_error("restore_database", f"Backup file not found: {backup_path}")
            return False
        try:
            self._verify_backup(backup_path)
            self.backup_database()  # safety copy of the current data
            db_manager.close_all()
            self._copy_database(backup_path, db_manager.db_path)
            db_manager.create_tables()
            log_system_event("RESTORE", f"Database restored from {backup_path}")
            return True
        except (OSError, sqlite3.Error, DatabaseError) as exc:
            log_error("restore_database", str(exc))
            return False

    def list_backups(self):
        folder = FILE_PATHS["backup_dir"]
        try:
            if not os.path.isdir(folder):
                return []
            paths = []
            for pattern in ("library_backup_*.db", "library_backup_*.sql"):
                paths.extend(glob.glob(os.path.join(folder, pattern)))
            return sorted(paths, reverse=True)
        except OSError as exc:
            log_error("list_backups", str(exc))
            return []

    def _auto_loop(self, interval_seconds):
        while not self._stop_event.wait(interval_seconds):
            self.backup_database()

    def start_auto_backup(self, interval_seconds=BACKUP_INTERVAL_SECONDS):
        """Start a daemon thread that backs up the database periodically."""
        if self._thread is not None and self._thread.is_alive():
            return
        self._stop_event.clear()
        self._thread = threading.Thread(
            target=self._auto_loop, args=(interval_seconds,), name="auto-backup", daemon=True
        )
        self._thread.start()
        log_system_event("AUTO_BACKUP", f"Periodic backup every {interval_seconds} seconds")

    def stop_auto_backup(self):
        self._stop_event.set()


backup_service = BackupService()
