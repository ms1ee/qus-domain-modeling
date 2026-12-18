"""Database backup, restore and periodic automatic backup."""
import glob
import os
import sqlite3
import threading
from datetime import datetime

from config.settings import BACKUP_INTERVAL_SECONDS, DB_TIMEOUT, FILE_PATHS
from utils.database import db_manager
from utils.logger import log_error, log_operation

BACKUP_PREFIX = "library_backup_"


class BackupManager:
    def __init__(self):
        self._stop_event = threading.Event()
        self._thread = None

    def create_backup(self, user="system"):
        """Create library_backup_<timestamp>.db in data/backup. Returns the path or None."""
        src_conn = None
        dst_conn = None
        try:
            os.makedirs(FILE_PATHS["backup_dir"], exist_ok=True)
            stamp = datetime.now().strftime("%Y%m%d_%H%M%S_%f")
            dest = os.path.join(FILE_PATHS["backup_dir"], f"{BACKUP_PREFIX}{stamp}.db")
            src_conn = sqlite3.connect(db_manager.db_path, timeout=DB_TIMEOUT)
            dst_conn = sqlite3.connect(dest)
            src_conn.backup(dst_conn)
            log_operation("backup", user, f"Backup created: {dest}")
            return dest
        except (OSError, sqlite3.Error) as exc:
            log_error("backup", str(exc))
            return None
        finally:
            if dst_conn is not None:
                dst_conn.close()
            if src_conn is not None:
                src_conn.close()

    def list_backups(self):
        """Return the sorted list of backup files in data/backup."""
        pattern = os.path.join(FILE_PATHS["backup_dir"], f"{BACKUP_PREFIX}*.db")
        return sorted(glob.glob(pattern))

    def restore_backup(self, path):
        """Restore the live database from a backup file. Returns True/False."""
        if not path or not os.path.isfile(path):
            log_error("restore", f"Backup file not found: {path}")
            return False
        self.create_backup("pre-restore")
        src_conn = None
        dst_conn = None
        try:
            db_manager.reset_pool()
            src_conn = sqlite3.connect(path, timeout=DB_TIMEOUT)
            dst_conn = sqlite3.connect(db_manager.db_path, timeout=DB_TIMEOUT)
            src_conn.backup(dst_conn)
        except (OSError, sqlite3.Error) as exc:
            log_error("restore", str(exc))
            return False
        finally:
            if dst_conn is not None:
                dst_conn.close()
            if src_conn is not None:
                src_conn.close()
        db_manager.ensure_schema()
        log_operation("restore", "system", f"Database restored from {path}")
        return True

    def start_periodic_backup(self, interval=BACKUP_INTERVAL_SECONDS):
        """Start a daemon thread that creates backups at the given interval."""
        if self._thread is not None and self._thread.is_alive():
            return
        self._stop_event.clear()

        def _loop():
            while not self._stop_event.wait(interval):
                self.create_backup("scheduler")

        self._thread = threading.Thread(target=_loop, name="periodic-backup", daemon=True)
        self._thread.start()

    def stop_periodic_backup(self):
        self._stop_event.set()


backup_manager = BackupManager()
