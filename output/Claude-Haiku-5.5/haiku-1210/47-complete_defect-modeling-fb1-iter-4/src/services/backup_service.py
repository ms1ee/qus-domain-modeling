"""Database backup, restore and periodic automatic backups."""
import os
import sqlite3
import threading
from datetime import datetime

from config.settings import AUTO_BACKUP_INTERVAL_SECONDS, FILE_PATHS
from utils.database import db_manager
from utils.logger import log_error, log_system_event

BACKUP_PREFIX = "library_backup_"
BACKUP_EXTENSIONS = (".db", ".sql")


class BackupService:
    def __init__(self, backup_dir=None):
        self.backup_dir = backup_dir or FILE_PATHS["backup_dir"]

    @staticmethod
    def _copy_database(source_path, target_path):
        source = sqlite3.connect(source_path)
        target = sqlite3.connect(target_path)
        try:
            source.backup(target)
        finally:
            target.close()
            source.close()

    def backup_database(self):
        """Create a timestamped backup in data/backup. Returns the path or None."""
        try:
            os.makedirs(self.backup_dir, exist_ok=True)
            stamp = datetime.now().strftime("%Y%m%d_%H%M%S_%f")
            path = os.path.join(self.backup_dir, f"{BACKUP_PREFIX}{stamp}.db")
            with db_manager.write_lock:
                self._copy_database(db_manager.db_path, path)
            log_system_event("BACKUP", f"Database backed up to {path}")
            return path
        except (OSError, sqlite3.Error) as exc:
            log_error("BACKUP", str(exc))
            return None

    def _is_valid_backup(self, path):
        conn = None
        try:
            conn = sqlite3.connect(path)
            names = {row[0] for row in conn.execute(
                "SELECT name FROM sqlite_master WHERE type = 'table'").fetchall()}
            return {"user", "book", "user_book"}.issubset(names)
        except sqlite3.Error as exc:
            log_error("RESTORE_VALIDATE", str(exc))
            return False
        finally:
            if conn is not None:
                conn.close()

    def restore_database(self, backup_path):
        """Restore the database from a backup file. A safety backup is taken first. Returns bool."""
        try:
            if not backup_path or not os.path.isfile(backup_path):
                raise FileNotFoundError(f"Backup file not found: {backup_path}")
            if not self._is_valid_backup(backup_path):
                log_error("RESTORE", f"Invalid backup file: {backup_path}")
                return False
            self.backup_database()
            with db_manager.write_lock:
                self._copy_database(backup_path, db_manager.db_path)
            log_system_event("RESTORE", f"Database restored from {backup_path}")
            return True
        except FileNotFoundError as exc:
            log_error("RESTORE", str(exc))
            return False
        except PermissionError as exc:
            log_error("RESTORE", f"Permission denied: {exc}")
            return False
        except (OSError, sqlite3.Error) as exc:
            log_error("RESTORE", str(exc))
            return False

    def list_backups(self):
        try:
            names = os.listdir(self.backup_dir)
        except OSError as exc:
            log_error("BACKUP_LIST", str(exc))
            return []
        files = [os.path.join(self.backup_dir, name) for name in names
                 if name.startswith(BACKUP_PREFIX) and name.endswith(BACKUP_EXTENSIONS)]
        return sorted(files)


class AutoBackupScheduler:
    """Runs backup_database periodically on a daemon thread."""

    def __init__(self, interval_seconds=AUTO_BACKUP_INTERVAL_SECONDS, service=None):
        self.interval = interval_seconds
        self.service = service
        self._stop_event = threading.Event()
        self._thread = None

    def _run(self):
        while not self._stop_event.wait(self.interval):
            service = self.service or backup_service
            service.backup_database()

    def start(self):
        if self._thread is not None and self._thread.is_alive():
            return
        self._stop_event.clear()
        self._thread = threading.Thread(target=self._run, name="auto-backup", daemon=True)
        self._thread.start()
        log_system_event("AUTO_BACKUP", f"Automatic backup scheduled every {self.interval} seconds")

    def stop(self):
        self._stop_event.set()


backup_service = BackupService()
auto_backup_scheduler = AutoBackupScheduler()
