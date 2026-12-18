"""Database backup, restore and periodic automatic backups."""
import glob
import os
import sqlite3
import threading
import time

from config.settings import BACKUP_INTERVAL_SECONDS, FILE_PATHS
from utils.database import REQUIRED_TABLES, db_manager
from utils.logger import log_error, log_system_event


class BackupService:
    def __init__(self):
        self._stop_event = threading.Event()
        self._thread = None
        self._lock = threading.Lock()

    def backup_database(self):
        """Create a library_backup_*.db copy of the database. Returns the path or None."""
        source = None
        target = None
        try:
            os.makedirs(FILE_PATHS["backup_dir"], exist_ok=True)
            stamp = time.strftime("%Y%m%d_%H%M%S")
            dest = os.path.join(FILE_PATHS["backup_dir"], f"library_backup_{stamp}.db")
            source = db_manager.open_connection()
            target = sqlite3.connect(dest)
            source.backup(target)
            log_system_event("backup", f"created {dest}")
            return dest
        except (OSError, sqlite3.Error) as exc:
            log_error("backup", str(exc))
            return None
        finally:
            for conn in (target, source):
                if conn is not None:
                    try:
                        conn.close()
                    except sqlite3.Error:
                        pass

    @staticmethod
    def _is_valid_backup(path):
        conn = None
        try:
            conn = sqlite3.connect(path)
            rows = conn.execute("SELECT name FROM sqlite_master WHERE type = 'table'").fetchall()
            names = {row[0] for row in rows}
            return set(REQUIRED_TABLES).issubset(names)
        except (sqlite3.Error, OSError):
            return False
        finally:
            if conn is not None:
                conn.close()

    def restore_database(self, backup_path):
        """Restore the database from a backup file. Returns (bool, str)."""
        path = os.path.abspath(str(backup_path or "").strip().strip('"'))
        if not os.path.isfile(path):
            return False, f"Backup file not found: {path}"
        if not self._is_valid_backup(path):
            return False, "The selected file is not a valid library database backup."
        safety = self.backup_database()
        source = None
        target = None
        try:
            db_manager.close_all()
            source = sqlite3.connect(path)
            target = db_manager.open_connection()
            source.backup(target)
            db_manager.close_all()
            log_system_event("restore", f"restored from {path}")
            note = (f" Safety copy saved as {os.path.basename(safety)}." if safety
                    else " Warning: a safety copy could not be created.")
            return True, f"Database restored from {os.path.basename(path)}.{note}"
        except (OSError, sqlite3.Error) as exc:
            log_error("restore", str(exc))
            return False, "Restore failed. Check the logs for details."
        finally:
            for conn in (target, source):
                if conn is not None:
                    try:
                        conn.close()
                    except sqlite3.Error:
                        pass

    def list_backups(self):
        """Return sorted paths of backup files in data/backup."""
        try:
            folder = FILE_PATHS["backup_dir"]
            files = (glob.glob(os.path.join(folder, "library_backup_*.db"))
                     + glob.glob(os.path.join(folder, "library_backup_*.sql")))
            return sorted(files)
        except OSError as exc:
            log_error("list_backups", str(exc))
            return []

    def start_periodic_backup(self, interval_seconds=BACKUP_INTERVAL_SECONDS):
        """Start a background thread that backs up the database periodically."""
        with self._lock:
            if self._thread is not None and self._thread.is_alive() and not self._stop_event.is_set():
                return False
            self._stop_event.clear()
            self._thread = threading.Thread(target=self._loop, args=(interval_seconds,),
                                            name="periodic-backup", daemon=True)
            self._thread.start()
        log_system_event("periodic_backup", f"started, interval={interval_seconds}s")
        return True

    def _loop(self, interval):
        while not self._stop_event.wait(interval):
            self.backup_database()

    def stop_periodic_backup(self):
        self._stop_event.set()
        return True

    def is_periodic_running(self):
        return (self._thread is not None and self._thread.is_alive()
                and not self._stop_event.is_set())


backup_service = BackupService()
