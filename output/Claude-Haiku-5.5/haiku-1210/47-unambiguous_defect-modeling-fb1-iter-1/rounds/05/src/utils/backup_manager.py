"""Database backup, restore and periodic automatic backup."""
import glob
import os
import sqlite3
import threading
from datetime import datetime

from config.settings import BACKUP_INTERVAL_HOURS, FILE_PATHS, ensure_directories
from utils.database import db_manager, init_database
from utils.logger import log_error, log_operation, log_system_event


class BackupManager:
    def __init__(self):
        self._timer = None
        self._lock = threading.Lock()
        self._running = False
        self._interval_seconds = BACKUP_INTERVAL_HOURS * 3600

    def backup_database(self):
        """Create a timestamped backup in data/backup. Returns the file path or None."""
        try:
            ensure_directories()
        except OSError:
            pass
        name = f"library_backup_{datetime.now().strftime('%Y%m%d_%H%M%S')}.db"
        target = os.path.join(FILE_PATHS["backup_dir"], name)
        source = destination = None
        try:
            source = sqlite3.connect(db_manager.db_path)
            destination = sqlite3.connect(target)
            source.backup(destination)
            log_operation("backup", "system", f"backup created: {target}")
            return target
        except (sqlite3.Error, OSError) as exc:
            log_error("backup", str(exc))
            return None
        finally:
            for conn in (destination, source):
                if conn is not None:
                    conn.close()

    def restore_database(self, backup_path):
        """Restore the database from a backup file. Returns True on success."""
        if not backup_path or not os.path.isfile(backup_path):
            log_error("restore", f"backup file not found: {backup_path}")
            return False
        source = destination = None
        try:
            db_manager.close_all()
            source = sqlite3.connect(backup_path)
            destination = sqlite3.connect(db_manager.db_path)
            source.backup(destination)
        except (sqlite3.Error, OSError) as exc:
            log_error("restore", str(exc))
            return False
        finally:
            for conn in (destination, source):
                if conn is not None:
                    conn.close()
        init_database()
        log_operation("restore", "system", f"database restored from {backup_path}")
        return True

    def list_backups(self):
        """Return the backup files sorted by name (oldest first)."""
        pattern = os.path.join(FILE_PATHS["backup_dir"], "library_backup_*.db")
        try:
            return sorted(glob.glob(pattern))
        except OSError as exc:
            log_error("list_backups", str(exc))
            return []

    def start_periodic_backup(self, interval_hours=BACKUP_INTERVAL_HOURS):
        with self._lock:
            self._interval_seconds = interval_hours * 3600
            self._running = True
            self._schedule_locked()
        log_system_event("backup_scheduler", f"periodic backup every {interval_hours} hour(s)")

    def stop_periodic_backup(self):
        with self._lock:
            self._running = False
            if self._timer is not None:
                self._timer.cancel()
                self._timer = None

    def _schedule_locked(self):
        if not self._running:
            return
        self._timer = threading.Timer(self._interval_seconds, self._on_timer)
        self._timer.daemon = True
        self._timer.start()

    def _on_timer(self):
        try:
            self.backup_database()
        finally:
            with self._lock:
                self._schedule_locked()


backup_manager = BackupManager()
