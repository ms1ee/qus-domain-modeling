"""Database backup, recovery and periodic automatic backups."""

import glob
import os
import sqlite3
import threading
from datetime import datetime

from config.settings import FILE_PATHS
from utils.database import db_manager
from utils.logger import log_error, log_operation, log_system_event


class BackupService:
    """Creates and restores SQLite backups stored in data/backup."""

    def __init__(self):
        self._stop_event = threading.Event()
        self._thread = None

    def backup_database(self):
        """Create a timestamped backup file. Returns the path, or None on failure."""
        src = dst = None
        try:
            os.makedirs(FILE_PATHS["backup_dir"], exist_ok=True)
            name = f"library_backup_{datetime.now():%Y%m%d_%H%M%S}.db"
            dest_path = os.path.join(FILE_PATHS["backup_dir"], name)
            src = sqlite3.connect(db_manager.db_path, timeout=10)
            dst = sqlite3.connect(dest_path)
            src.backup(dst)
            log_operation("BACKUP", "system", f"backup created: {dest_path}")
            return dest_path
        except (OSError, sqlite3.Error) as exc:
            log_error("backup", str(exc))
            return None
        finally:
            for conn in (dst, src):
                if conn is not None:
                    conn.close()

    def list_backups(self):
        """Backup files sorted newest first."""
        pattern = os.path.join(FILE_PATHS["backup_dir"], "library_backup_*.db")
        return sorted(glob.glob(pattern), reverse=True)

    def restore_database(self, backup_path):
        """Restore the database from a backup file. Returns True on success."""
        if not backup_path or not os.path.isfile(backup_path):
            log_error("restore", f"backup file not found: {backup_path}")
            return False
        src = None
        try:
            src = sqlite3.connect(backup_path, timeout=10)
            tables = src.execute("SELECT name FROM sqlite_master WHERE type = 'table'").fetchall()
            table_names = {row[0] for row in tables}
            if "user" not in table_names or "book" not in table_names:
                log_error("restore", f"file is not a valid library backup: {backup_path}")
                return False
            self.backup_database()  # safety copy of the current data before overwriting
            db_manager.close_all()
            dst = sqlite3.connect(db_manager.db_path, timeout=10)
            try:
                src.backup(dst)
            finally:
                dst.close()
            db_manager.init_schema()
            log_system_event("RESTORE", f"database restored from {backup_path}")
            return True
        except (OSError, sqlite3.Error) as exc:
            log_error("restore", str(exc))
            return False
        finally:
            if src is not None:
                src.close()

    def start_auto_backup(self, interval_seconds):
        """Start a background daemon thread that backs up periodically."""
        if self._thread is not None and self._thread.is_alive():
            return
        self._stop_event.clear()

        def loop():
            while not self._stop_event.wait(interval_seconds):
                self.backup_database()

        self._thread = threading.Thread(target=loop, name="auto-backup", daemon=True)
        self._thread.start()
        log_system_event("AUTO_BACKUP", f"automatic backup every {interval_seconds} seconds")

    def stop_auto_backup(self):
        self._stop_event.set()


backup_service = BackupService()
