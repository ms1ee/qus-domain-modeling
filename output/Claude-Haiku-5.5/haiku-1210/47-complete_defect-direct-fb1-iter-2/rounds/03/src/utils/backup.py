"""Database backup, recovery and periodic automatic backup."""
import glob
import os
import sqlite3
import threading
from datetime import datetime

from config.settings import FILE_PATHS, ensure_directories
from utils.database import db_manager
from utils.logger import log_error, log_system_event

BACKUP_PATTERN = "library_backup_*.db"


class BackupManager:
    """Creates, lists and restores SQLite backups stored in data/backup."""

    def __init__(self):
        self._stop_event = threading.Event()
        self._thread = None
        self._lock = threading.Lock()

    def create_backup(self):
        """Create a backup file. Returns its path or None on failure."""
        ensure_directories()
        stamp = datetime.now().strftime("%Y%m%d_%H%M%S_%f")
        target = os.path.join(FILE_PATHS["backup_dir"], f"library_backup_{stamp}.db")
        source = None
        dest = None
        try:
            source = sqlite3.connect(db_manager.db_path, timeout=10)
            dest = sqlite3.connect(target)
            source.backup(dest)
        except (sqlite3.Error, OSError) as exc:
            log_error("backup", str(exc))
            return None
        finally:
            for conn in (dest, source):
                if conn is not None:
                    conn.close()
        log_system_event("backup", f"Backup created: {target}")
        return target

    def list_backups(self):
        """Return the sorted list of backup file paths."""
        try:
            return sorted(glob.glob(os.path.join(FILE_PATHS["backup_dir"], BACKUP_PATTERN)))
        except OSError as exc:
            log_error("list_backups", str(exc))
            return []

    def restore_backup(self, backup_path):
        """Restore the database from backup_path. Returns True on success."""
        if not backup_path or not os.path.isfile(backup_path):
            log_error("restore_backup", f"Backup file not found: {backup_path}")
            return False
        if self.create_backup() is None:
            log_error("restore_backup", "Safety backup failed; restore aborted")
            return False
        source = None
        target = None
        try:
            source = sqlite3.connect(backup_path)
            tables = {row[0] for row in source.execute("SELECT name FROM sqlite_master WHERE type = 'table'")}
            if "user" not in tables or "book" not in tables:
                log_error("restore_backup", "File is not a valid library backup")
                return False
            db_manager.close_all()
            target = sqlite3.connect(db_manager.db_path, timeout=10)
            source.backup(target)
        except (sqlite3.Error, OSError) as exc:
            log_error("restore_backup", str(exc))
            return False
        finally:
            for conn in (target, source):
                if conn is not None:
                    conn.close()
        log_system_event("restore", f"Database restored from {backup_path}")
        return True

    def start_periodic(self, interval_hours):
        """Start a daemon thread creating backups every interval_hours."""
        with self._lock:
            if self._thread is not None and self._thread.is_alive():
                return
            seconds = max(60.0, float(interval_hours) * 3600)
            self._stop_event.clear()

            def _loop():
                while not self._stop_event.wait(seconds):
                    self.create_backup()

            self._thread = threading.Thread(target=_loop, name="auto-backup", daemon=True)
            self._thread.start()
        log_system_event("auto_backup", f"Periodic backup scheduled every {interval_hours} hour(s)")

    def stop_periodic(self):
        """Stop the periodic backup thread."""
        self._stop_event.set()


backup_manager = BackupManager()
