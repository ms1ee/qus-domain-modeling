"""Database backup, recovery and periodic automatic backups (data/backup)."""
import datetime
import glob
import os
import sqlite3
import threading

from config.settings import FILE_PATHS, BACKUP_INTERVAL_SECONDS
from utils.logger import log_error, log_operation, log_system_event

BACKUP_PREFIX = "library_backup_"


class BackupManager:
    def __init__(self):
        self._timer = None
        self._lock = threading.Lock()
        self._active = False
        self.interval_seconds = BACKUP_INTERVAL_SECONDS

    @property
    def backup_dir(self) -> str:
        return FILE_PATHS["backup_dir"]

    def create_backup(self):
        """Copy the live database into data/backup. Returns the file path or None."""
        from utils.database import db_manager

        source = target_conn = None
        try:
            os.makedirs(self.backup_dir, exist_ok=True)
            stamp = datetime.datetime.now().strftime("%Y%m%d_%H%M%S")
            target = os.path.join(self.backup_dir, f"{BACKUP_PREFIX}{stamp}.db")
            source = sqlite3.connect(db_manager.db_path, timeout=10)
            target_conn = sqlite3.connect(target)
            source.backup(target_conn)
            log_operation("backup", "system", f"backup created: {target}")
            return target
        except (sqlite3.Error, OSError) as exc:
            log_error("backup", f"backup failed: {exc}")
            return None
        finally:
            for conn in (source, target_conn):
                if conn is not None:
                    conn.close()

    def restore_backup(self, backup_path) -> bool:
        """Replace the live database with the given backup file."""
        from utils.database import db_manager

        if not backup_path or not os.path.isfile(backup_path):
            log_error("restore", f"backup file not found: {backup_path}")
            return False
        source = target = None
        try:
            source = sqlite3.connect(backup_path, timeout=10)
            source.execute("SELECT name FROM sqlite_master").fetchall()  # validates the file
            self.create_backup()  # safety snapshot of the current data
            db_manager.close_all()
            target = sqlite3.connect(db_manager.db_path, timeout=10)
            source.backup(target)
            db_manager.create_schema()
            log_system_event("restore", f"database restored from {backup_path}")
            return True
        except (sqlite3.Error, OSError) as exc:
            log_error("restore", f"restore failed: {exc}")
            return False
        finally:
            for conn in (source, target):
                if conn is not None:
                    conn.close()

    def list_backups(self) -> list:
        pattern = os.path.join(self.backup_dir, f"{BACKUP_PREFIX}*.db")
        return sorted(glob.glob(pattern))

    def start_periodic_backup(self, interval_seconds=None) -> None:
        with self._lock:
            if interval_seconds:
                self.interval_seconds = interval_seconds
            self._active = True
            self._schedule_locked()

    def stop_periodic_backup(self) -> None:
        with self._lock:
            self._active = False
            if self._timer is not None:
                self._timer.cancel()
                self._timer = None

    def _schedule_locked(self) -> None:
        if self._timer is not None:
            self._timer.cancel()
        self._timer = threading.Timer(self.interval_seconds, self._run_periodic)
        self._timer.daemon = True
        self._timer.start()

    def _run_periodic(self) -> None:
        self.create_backup()
        with self._lock:
            if self._active:
                self._schedule_locked()


backup_manager = BackupManager()
