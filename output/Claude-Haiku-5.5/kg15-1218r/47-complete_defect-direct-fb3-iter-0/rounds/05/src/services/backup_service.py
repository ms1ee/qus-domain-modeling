"""Backup and recovery service with periodic automatic backups."""
import os
import sqlite3
import threading
from datetime import datetime
from pathlib import Path

from config.settings import BACKUP_INTERVAL_HOURS, FILE_PATHS
from utils.database import db_manager
from utils.logger import log_error, log_operation, log_system_event


class BackupService:
    """Creates, lists and restores SQLite database backups."""

    def __init__(self):
        self._thread = None
        self._stop_event = threading.Event()

    @staticmethod
    def _copy_db(source, destination):
        src = sqlite3.connect(source)
        dst = sqlite3.connect(destination)
        try:
            src.backup(dst)
        finally:
            dst.close()
            src.close()

    def backup_database(self):
        """Create a timestamped backup in data/backup. Returns the path or None."""
        try:
            os.makedirs(FILE_PATHS["backup_dir"], exist_ok=True)
            stamp = datetime.now().strftime("%Y%m%d_%H%M%S_%f")
            destination = os.path.join(FILE_PATHS["backup_dir"], f"library_backup_{stamp}.db")
            self._copy_db(db_manager.db_path, destination)
            log_system_event("BACKUP", f"backup created: {destination}")
            return destination
        except (OSError, sqlite3.Error) as exc:
            log_error("backup_database", f"{type(exc).__name__}: {exc}")
            return None

    @staticmethod
    def _verify_backup(path):
        uri = Path(path).resolve().as_uri() + "?mode=ro"
        conn = sqlite3.connect(uri, uri=True)
        try:
            rows = conn.execute("SELECT name FROM sqlite_master WHERE type='table' AND name='user'").fetchall()
        finally:
            conn.close()
        if not rows:
            raise ValueError("The file does not contain the library database tables.")

    def restore_database(self, backup_path):
        """Restore the database from a backup file (a safety backup is made first). Returns bool."""
        path = os.path.abspath(os.path.expanduser(str(backup_path or "").strip())) if backup_path else ""
        try:
            if not path or not os.path.isfile(path):
                raise FileNotFoundError(path)
            self._verify_backup(path)
            safety = self.backup_database()
            db_manager.close_all()
            self._copy_db(path, db_manager.db_path)
            db_manager.close_all()
            log_system_event("RESTORE", f"restored from {path}; safety backup {safety}")
            log_operation("RESTORE", "system", f"database restored from {path}")
            return True
        except FileNotFoundError:
            log_error("restore_database", "backup file not found")
            return False
        except PermissionError:
            log_error("restore_database", "permission denied")
            return False
        except (OSError, sqlite3.Error, ValueError) as exc:
            log_error("restore_database", f"{type(exc).__name__}: {exc}")
            return False

    def list_backups(self):
        """Return backup file paths, newest first."""
        folder = FILE_PATHS["backup_dir"]
        try:
            names = [
                os.path.join(folder, name)
                for name in os.listdir(folder)
                if name.startswith("library_backup_") and name.endswith(".db")
            ]
        except OSError:
            return []
        return sorted(names, reverse=True)

    def start_periodic_backup(self, interval_hours=BACKUP_INTERVAL_HOURS):
        """Start a background thread that backs up the database periodically."""
        if self._thread is not None and self._thread.is_alive():
            return self._thread
        self._stop_event.clear()

        def _loop():
            while not self._stop_event.wait(interval_hours * 3600):
                self.backup_database()

        self._thread = threading.Thread(target=_loop, name="periodic-backup", daemon=True)
        self._thread.start()
        log_system_event("BACKUP_SCHEDULE", f"periodic backup every {interval_hours} hour(s)")
        return self._thread

    def stop_periodic_backup(self):
        self._stop_event.set()


backup_service = BackupService()
