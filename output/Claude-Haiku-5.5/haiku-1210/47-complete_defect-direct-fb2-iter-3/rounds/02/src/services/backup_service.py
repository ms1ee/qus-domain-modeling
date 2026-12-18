"""Database backup, recovery and periodic automatic backup."""
import glob
import os
import sqlite3
import threading
from datetime import datetime

from config.settings import BACKUP_DIR, BACKUP_INTERVAL_SECONDS, ensure_directories
from utils.database import db_manager, init_database
from utils.logger import log_error, log_system_event


class BackupService:
    BACKUP_PATTERN = "library_backup_*.db"

    def __init__(self):
        self._lock = threading.Lock()
        self._stop_event = threading.Event()
        self._thread = None
        self.last_backup = None

    def backup_database(self):
        """Create a timestamped backup in data/backup. Returns (success, path_or_message)."""
        ensure_directories()
        os.makedirs(BACKUP_DIR, exist_ok=True)
        stamp = datetime.now().strftime("%Y%m%d_%H%M%S")
        dest = os.path.join(str(BACKUP_DIR), f"library_backup_{stamp}.db")
        src = dst = None
        try:
            src = sqlite3.connect(db_manager.db_path)
            dst = sqlite3.connect(dest)
            src.backup(dst)
        except (sqlite3.Error, OSError) as exc:
            log_error("backup", str(exc))
            return False, "Backup failed. Check the log for details."
        finally:
            for conn in (src, dst):
                if conn is not None:
                    try:
                        conn.close()
                    except sqlite3.Error:
                        pass
        self.last_backup = dest
        log_system_event("backup", f"database backed up to {dest}")
        return True, dest

    def list_backups(self):
        return sorted(glob.glob(os.path.join(str(BACKUP_DIR), self.BACKUP_PATTERN)))

    def restore_database(self, backup_path):
        """Restore the live database from a backup file. Returns (success, message)."""
        path = "" if backup_path is None else str(backup_path).strip()
        if not path or not os.path.isfile(path):
            return False, "Backup file not found."
        src = dst = None
        try:
            src = sqlite3.connect(path)
            tables = src.execute(
                "SELECT name FROM sqlite_master WHERE type = 'table' AND name = 'user'"
            ).fetchall()
            if not tables:
                return False, "The selected file is not a valid library backup."
            dst = sqlite3.connect(db_manager.db_path)
            src.backup(dst)
        except (sqlite3.Error, OSError) as exc:
            log_error("restore", str(exc))
            return False, "Restore failed: the file is not a readable database or access was denied."
        finally:
            for conn in (src, dst):
                if conn is not None:
                    try:
                        conn.close()
                    except sqlite3.Error:
                        pass
        try:
            init_database()
        except Exception as exc:  # noqa: BLE001
            log_error("restore_init", str(exc))
        log_system_event("restore", f"database restored from {path}")
        return True, f"Database restored from {path}."

    def start_periodic_backup(self, interval=BACKUP_INTERVAL_SECONDS):
        """Start a daemon thread that backs up the database periodically."""
        with self._lock:
            if self._thread is not None and self._thread.is_alive():
                return False
            self._stop_event.clear()
            self._thread = threading.Thread(
                target=self._loop, args=(interval,), name="periodic-backup", daemon=True
            )
            self._thread.start()
        log_system_event("periodic_backup", f"started with interval {interval}s")
        return True

    def stop_periodic_backup(self):
        self._stop_event.set()

    def is_periodic_backup_running(self):
        return self._thread is not None and self._thread.is_alive()

    def _loop(self, interval):
        while not self._stop_event.wait(interval):
            ok, message = self.backup_database()
            log_system_event("periodic_backup", "success" if ok else f"failed: {message}")


backup_service = BackupService()
