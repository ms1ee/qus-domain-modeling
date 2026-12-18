"""Database backup, restore and periodic automatic backup."""
import glob
import os
import sqlite3
import threading
import time
from contextlib import closing
from datetime import datetime

from config.settings import BACKUP_INTERVAL_HOURS, FILE_PATHS
from utils.database import db_manager
from utils.logger import log_error, log_system_event


class BackupService:
    """Creates and restores SQLite backups in data/backup."""

    def __init__(self):
        self._backup_dir = FILE_PATHS["backup_dir"]
        self._stop_event = threading.Event()
        self._thread = None

    def backup_database(self):
        """Copy the live database to library_backup_YYYYmmdd_HHMMSS.db. Returns the path or None."""
        try:
            os.makedirs(self._backup_dir, exist_ok=True)
            name = f"library_backup_{datetime.now().strftime('%Y%m%d_%H%M%S')}.db"
            destination = os.path.join(self._backup_dir, name)
            with closing(sqlite3.connect(db_manager.db_path, timeout=10)) as source:
                with closing(sqlite3.connect(destination)) as target:
                    source.backup(target)
            log_system_event("BACKUP", f"backup written to {destination}")
            return destination
        except (OSError, sqlite3.Error) as exc:
            log_error("backup_database", str(exc))
            return None

    def list_backups(self):
        """Return the backup files sorted oldest to newest."""
        try:
            return sorted(glob.glob(os.path.join(self._backup_dir, "library_backup_*.db")))
        except OSError:
            return []

    def backup_if_due(self, hours=BACKUP_INTERVAL_HOURS):
        """Create a backup when none exists within the last `hours` hours."""
        try:
            backups = self.list_backups()
            if backups:
                newest = os.path.getmtime(backups[-1])
                if time.time() - newest < hours * 3600:
                    return None
            return self.backup_database()
        except OSError as exc:
            log_error("backup_if_due", str(exc))
            return None

    def restore_database(self, backup_path):
        """Replace the live database with a backup file. Returns True on success."""
        if not backup_path or not os.path.isfile(backup_path):
            log_error("restore_database", f"backup file not found: {backup_path}")
            return False
        try:
            with closing(sqlite3.connect(backup_path)) as probe:
                found = probe.execute(
                    "SELECT COUNT(*) FROM sqlite_master WHERE type = 'table' AND name = 'user'"
                ).fetchone()[0]
            if not found:
                log_error("restore_database", "selected file is not a library backup")
                return False
            self.backup_database()  # safety copy of the current data
            db_manager.close_all()
            with closing(sqlite3.connect(db_manager.db_path)) as target:
                with closing(sqlite3.connect(backup_path)) as source:
                    source.backup(target)
            log_system_event("RESTORE", f"database restored from {backup_path}")
            return True
        except (OSError, sqlite3.Error) as exc:
            log_error("restore_database", str(exc))
            return False

    def start_periodic_backup(self, interval_hours=BACKUP_INTERVAL_HOURS):
        """Start a daemon thread that creates a backup every interval."""
        if self._thread is not None and self._thread.is_alive():
            return self._thread
        interval = max(60.0, interval_hours * 3600.0)
        self._stop_event.clear()

        def _loop():
            while not self._stop_event.wait(interval):
                self.backup_database()

        self._thread = threading.Thread(target=_loop, name="periodic-backup", daemon=True)
        self._thread.start()
        log_system_event("BACKUP_SCHEDULE", f"periodic backup every {interval_hours} hour(s)")
        return self._thread

    def stop_periodic_backup(self):
        self._stop_event.set()


backup_service = BackupService()
