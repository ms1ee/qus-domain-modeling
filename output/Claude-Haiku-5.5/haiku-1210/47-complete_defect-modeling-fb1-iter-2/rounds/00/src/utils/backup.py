"""Data backup and recovery utilities."""
import glob
import os
import sqlite3
import threading
from datetime import datetime

from config.settings import AUTO_BACKUP_INTERVAL_SECONDS, FILE_PATHS
from utils.database import db_manager
from utils.logger import log_error, log_system_event

SQLITE_HEADER = b"SQLite format 3\x00"


class BackupManager:
    """Creates, lists and restores SQLite backups; supports periodic backups."""

    def __init__(self):
        self._stop_event = threading.Event()
        self._thread = None

    def create_backup(self):
        """Create a backup file in data/backup. Returns the path or None."""
        backup_dir = FILE_PATHS["backup_dir"]
        stamp = datetime.now().strftime("%Y%m%d_%H%M%S_%f")
        target = os.path.join(backup_dir, f"library_backup_{stamp}.db")
        src = dst = None
        try:
            os.makedirs(backup_dir, exist_ok=True)
            src = sqlite3.connect(db_manager.db_path, timeout=10)
            dst = sqlite3.connect(target)
            src.backup(dst)
        except (sqlite3.Error, OSError) as exc:
            log_error("BACKUP", f"create failed: {exc}")
            return None
        finally:
            for conn in (src, dst):
                if conn is not None:
                    try:
                        conn.close()
                    except sqlite3.Error:
                        pass
        log_system_event("BACKUP", f"created {target}")
        return target

    def list_backups(self):
        """Return sorted backup file paths."""
        try:
            return sorted(glob.glob(os.path.join(FILE_PATHS["backup_dir"], "library_backup_*.db")))
        except OSError:
            return []

    def restore_backup(self, backup_path):
        """Restore the database from a backup file. Returns True on success."""
        if not backup_path or not os.path.isfile(backup_path):
            log_error("RESTORE", f"backup not found: {backup_path}")
            return False
        try:
            with open(backup_path, "rb") as fh:
                header = fh.read(16)
        except (OSError, PermissionError) as exc:
            log_error("RESTORE", f"cannot read backup: {exc}")
            return False
        if header != SQLITE_HEADER:
            log_error("RESTORE", "file is not a valid SQLite database")
            return False
        # Keep a safety copy of the current data before overwriting it.
        self.create_backup()
        src = dst = None
        try:
            src = sqlite3.connect(backup_path, timeout=10)
            dst = sqlite3.connect(db_manager.db_path, timeout=10)
            src.backup(dst)
        except (sqlite3.Error, OSError) as exc:
            log_error("RESTORE", f"restore failed: {exc}")
            return False
        finally:
            for conn in (src, dst):
                if conn is not None:
                    try:
                        conn.close()
                    except sqlite3.Error:
                        pass
        log_system_event("RESTORE", f"restored from {backup_path}")
        return True

    def _loop(self, interval):
        while not self._stop_event.wait(interval):
            self.create_backup()

    def start_periodic_backup(self, interval_seconds=AUTO_BACKUP_INTERVAL_SECONDS):
        """Start a daemon thread that creates backups periodically."""
        if self._thread is not None and self._thread.is_alive():
            return self._thread
        self._stop_event.clear()
        self._thread = threading.Thread(target=self._loop, args=(interval_seconds,), daemon=True)
        self._thread.start()
        log_system_event("BACKUP", f"periodic backup every {interval_seconds}s")
        return self._thread

    def stop_periodic_backup(self):
        self._stop_event.set()


backup_manager = BackupManager()
