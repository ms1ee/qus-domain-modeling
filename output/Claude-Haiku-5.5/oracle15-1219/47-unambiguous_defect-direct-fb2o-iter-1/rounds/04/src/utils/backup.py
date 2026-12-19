"""Database backup, recovery and periodic automatic backup (data/backup directory)."""
import os
import sqlite3
import threading
from datetime import datetime

from config.settings import BACKUP_INTERVAL_HOURS, DB_TIMEOUT_SECONDS, FILE_PATHS
from utils.database import db_manager
from utils.logger import log_error, log_operation, log_system_event


class BackupManager:
    PREFIX = "library_backup_"

    def __init__(self):
        self._lock = threading.Lock()
        self._timer = None
        self._running = False
        self._interval_seconds = BACKUP_INTERVAL_HOURS * 3600

    def backup_database(self):
        """Create a backup file in data/backup. Returns the path, or None on failure."""
        try:
            backup_dir = FILE_PATHS["backup_dir"]
            os.makedirs(backup_dir, exist_ok=True)
            stamp = datetime.now().strftime("%Y%m%d_%H%M%S")
            target = os.path.join(backup_dir, f"{self.PREFIX}{stamp}.db")
            source = sqlite3.connect(db_manager.db_path, timeout=DB_TIMEOUT_SECONDS)
            destination = sqlite3.connect(target)
            try:
                source.backup(destination)
            finally:
                destination.close()
                source.close()
            log_operation("backup", "system", f"file={target}")
            return target
        except (sqlite3.Error, OSError) as exc:
            log_error("backup", str(exc))
            return None

    def list_backups(self):
        """Return backup file paths, newest first. Returns [] if none or unreadable."""
        try:
            backup_dir = FILE_PATHS["backup_dir"]
            names = [name for name in os.listdir(backup_dir)
                     if name.startswith(self.PREFIX) and name.endswith(".db")]
            return [os.path.join(backup_dir, name) for name in sorted(names, reverse=True)]
        except OSError as exc:
            log_error("list_backups", str(exc))
            return []

    def restore_database(self, backup_path):
        """Restore the database from a backup file. Returns True on success, False otherwise."""
        if not backup_path or not os.path.isfile(backup_path):
            log_error("restore", f"backup file not found: {backup_path}")
            return False
        try:
            verify = sqlite3.connect(backup_path)
            try:
                verify.execute("SELECT name FROM sqlite_master").fetchall()
            finally:
                verify.close()

            if os.path.isfile(db_manager.db_path) and self.backup_database() is None:
                log_error("restore", "pre-restore backup failed; restore aborted")
                return False

            source = sqlite3.connect(backup_path)
            destination = sqlite3.connect(db_manager.db_path, timeout=DB_TIMEOUT_SECONDS)
            try:
                source.backup(destination)
            finally:
                destination.close()
                source.close()
            db_manager.initialize()
            log_operation("restore", "system", f"source={backup_path}")
            return True
        except (sqlite3.Error, OSError) as exc:
            log_error("restore", str(exc))
            return False

    # ----- periodic automatic backup --------------------------------------
    def start_periodic_backup(self, interval_hours=None):
        """Start automatic backups every `interval_hours`. Returns False if already running."""
        with self._lock:
            if self._running:
                return False
            hours = interval_hours if interval_hours else BACKUP_INTERVAL_HOURS
            self._interval_seconds = hours * 3600
            self._running = True
            self._schedule()
        log_system_event("periodic_backup_started", f"interval_hours={hours}")
        return True

    def _schedule(self):
        self._timer = threading.Timer(self._interval_seconds, self._run_scheduled)
        self._timer.daemon = True
        self._timer.start()

    def _run_scheduled(self):
        self.backup_database()
        with self._lock:
            if self._running:
                self._schedule()

    def stop_periodic_backup(self):
        with self._lock:
            self._running = False
            if self._timer is not None:
                self._timer.cancel()
                self._timer = None
        log_system_event("periodic_backup_stopped", "automatic backup disabled")

    def is_periodic_running(self):
        with self._lock:
            return self._running


backup_manager = BackupManager()
