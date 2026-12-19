"""Database backup, restore and periodic automatic backup."""
import glob
import os
import shutil
import sqlite3
import threading
from datetime import datetime

from config.settings import BACKUP_INTERVAL_HOURS, FILE_PATHS, DB_TIMEOUT_SECONDS, ensure_directories
from utils.database import db_manager, init_database
from utils.logger import log_error, log_system_event


class BackupManager:
    BACKUP_GLOB = "library_backup_*.db"

    def __init__(self):
        self._stop_event = threading.Event()
        self._thread = None
        self.last_backup = None

    def create_backup(self):
        """Copy the live database into data/backup. Returns the backup path or None."""
        try:
            ensure_directories()
            source = db_manager.db_path
            if not os.path.isfile(source):
                raise FileNotFoundError(f"Database file not found: {source}")
            name = f"library_backup_{datetime.now():%Y%m%d_%H%M%S_%f}.db"
            target = os.path.join(FILE_PATHS["backup_dir"], name)
            src_conn = sqlite3.connect(source, timeout=DB_TIMEOUT_SECONDS)
            dst_conn = None
            try:
                dst_conn = sqlite3.connect(target)
                src_conn.backup(dst_conn)
            finally:
                if dst_conn is not None:
                    dst_conn.close()
                src_conn.close()
            self.last_backup = target
            log_system_event("backup_created", target)
            return target
        except (OSError, sqlite3.Error) as exc:
            log_error("backup_create", str(exc))
            return None

    def list_backups(self):
        """Return available backup files sorted by name (oldest first)."""
        try:
            ensure_directories()
            return sorted(glob.glob(os.path.join(FILE_PATHS["backup_dir"], self.BACKUP_GLOB)))
        except OSError as exc:
            log_error("backup_list", str(exc))
            return []

    @staticmethod
    def _is_valid_database(path):
        conn = None
        try:
            conn = sqlite3.connect(path, timeout=DB_TIMEOUT_SECONDS)
            rows = conn.execute("SELECT name FROM sqlite_master WHERE type = 'table'").fetchall()
            names = {row[0] for row in rows}
            return {"user", "book", "user_book"}.issubset(names)
        except sqlite3.Error:
            return False
        finally:
            if conn is not None:
                conn.close()

    def restore_backup(self, backup_path):
        """Replace the live database with a backup. A safety backup is made first."""
        try:
            if not os.path.isfile(backup_path):
                raise FileNotFoundError(f"Backup file not found: {backup_path}")
            if not self._is_valid_database(backup_path):
                log_error("backup_restore", f"invalid backup file: {backup_path}")
                return False
            self.create_backup()  # safety copy of current data
            db_manager.close_all()
            shutil.copyfile(backup_path, db_manager.db_path)
            init_database(verbose=False)
            log_system_event("backup_restored", backup_path)
            return True
        except (OSError, sqlite3.Error) as exc:
            log_error("backup_restore", str(exc))
            return False

    def start_periodic_backup(self, interval_hours=BACKUP_INTERVAL_HOURS):
        """Start a daemon thread that creates a backup every interval_hours."""
        if self._thread is not None and self._thread.is_alive():
            return
        interval_seconds = max(1, int(interval_hours * 3600))

        def _loop():
            while not self._stop_event.wait(interval_seconds):
                self.create_backup()

        self._thread = threading.Thread(target=_loop, name="auto-backup", daemon=True)
        self._thread.start()
        log_system_event("periodic_backup_started", f"every {interval_hours} hour(s)")

    def stop(self):
        self._stop_event.set()


backup_manager = BackupManager()
