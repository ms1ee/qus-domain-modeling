"""Database backup, restore, and periodic automatic backups (saved to data/backup)."""
import os
import sqlite3
import threading
from datetime import datetime

from config.settings import BACKUP_INTERVAL_HOURS, FILE_PATHS
from utils.database import db_manager
from utils.logger import log_error, log_operation, log_system_event

BACKUP_PREFIX = "library_backup_"


class BackupService:
    def __init__(self, backup_dir=None):
        self.backup_dir = backup_dir or FILE_PATHS["backup_dir"]
        self._stop_event = threading.Event()
        self._thread = None
        self._lock = threading.Lock()

    def create_backup(self):
        """Create a consistent snapshot of the database. Returns the backup path or None."""
        try:
            os.makedirs(self.backup_dir, exist_ok=True)
            stamp = datetime.now().strftime("%Y%m%d_%H%M%S")
            path = os.path.join(self.backup_dir, f"{BACKUP_PREFIX}{stamp}.db")
            source = sqlite3.connect(db_manager.db_path)
            try:
                target = sqlite3.connect(path)
                try:
                    source.backup(target)
                finally:
                    target.close()
            finally:
                source.close()
            log_operation("backup", "system", f"created {path}")
            return path
        except (sqlite3.Error, OSError) as exc:
            log_error("backup", str(exc))
            return None

    def restore_backup(self, backup_path):
        """Restore the database from a backup file. Returns True on success."""
        if not backup_path or not os.path.isfile(backup_path):
            log_error("restore", f"backup file not found: {backup_path}")
            return False
        try:
            probe = sqlite3.connect(backup_path)
            try:
                probe.execute("SELECT name FROM sqlite_master").fetchall()
            finally:
                probe.close()
        except sqlite3.Error as exc:
            log_error("restore", f"invalid backup file: {exc}")
            return False

        self.create_backup()  # safety snapshot of the current state before overwriting
        try:
            source = sqlite3.connect(backup_path)
            target = sqlite3.connect(db_manager.db_path)
            try:
                source.backup(target)
            finally:
                source.close()
                target.close()
        except (sqlite3.Error, OSError) as exc:
            log_error("restore", str(exc))
            return False
        db_manager.initialize_schema()
        log_operation("restore", "system", f"restored from {backup_path}")
        return True

    def list_backups(self):
        try:
            if not os.path.isdir(self.backup_dir):
                return []
            names = [
                name for name in os.listdir(self.backup_dir)
                if name.startswith(BACKUP_PREFIX) and name.endswith(".db")
            ]
            return [os.path.join(self.backup_dir, name) for name in sorted(names)]
        except OSError as exc:
            log_error("list_backups", str(exc))
            return []

    def start_periodic_backup(self, interval_hours=BACKUP_INTERVAL_HOURS):
        """Start a background thread that creates backups periodically. Returns False if already running."""
        with self._lock:
            if self._thread is not None and self._thread.is_alive():
                return False
            self._stop_event.clear()
            self._thread = threading.Thread(
                target=self._run_periodic,
                args=(interval_hours * 3600,),
                name="periodic-backup",
                daemon=True,
            )
            self._thread.start()
        log_system_event("backup", f"periodic backup started (every {interval_hours} hour(s))")
        return True

    def _run_periodic(self, interval_seconds):
        while not self._stop_event.wait(interval_seconds):
            self.create_backup()

    def stop_periodic_backup(self):
        self._stop_event.set()


backup_service = BackupService()
