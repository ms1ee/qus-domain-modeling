"""Database backup, recovery and periodic automatic backup."""
import glob
import os
import sqlite3
import threading
from datetime import datetime

from config.settings import AUTO_BACKUP_INTERVAL_SECONDS, FILE_PATHS
from utils.database import db_manager
from utils.logger import log_error, log_operation, log_system_event


class BackupService:
    """Creates library_backup_*.db files in data/backup and restores them."""

    def __init__(self):
        self._lock = threading.Lock()
        self._timer = None
        self._interval = AUTO_BACKUP_INTERVAL_SECONDS
        self._active = False

    @staticmethod
    def _copy_database(source, target):
        src = sqlite3.connect(source, timeout=10)
        try:
            dst = sqlite3.connect(target)
            try:
                src.backup(dst)
            finally:
                dst.close()
        finally:
            src.close()

    def create_backup(self, target_path=None):
        """Create a backup file. Returns the backup path or None on failure."""
        try:
            os.makedirs(FILE_PATHS["backup_dir"], exist_ok=True)
            if target_path is None:
                base = os.path.join(FILE_PATHS["backup_dir"],
                                    f"library_backup_{datetime.now().strftime('%Y%m%d_%H%M%S')}")
                target_path = base + ".db"
                counter = 1
                while os.path.exists(target_path):
                    target_path = f"{base}_{counter}.db"
                    counter += 1
            with db_manager.write_lock:
                self._copy_database(db_manager.db_path, target_path)
        except (sqlite3.Error, OSError) as exc:
            log_error("backup", str(exc))
            return None
        log_operation("BACKUP", "system", f"Backup created: {target_path}")
        return target_path

    def list_backups(self):
        """Return backup file paths, newest first."""
        try:
            names = os.listdir(FILE_PATHS["backup_dir"])
        except OSError:
            return []
        files = [
            os.path.join(FILE_PATHS["backup_dir"], name)
            for name in names
            if name.startswith("library_backup_") and name.endswith((".db", ".sql"))
        ]
        return sorted(files, reverse=True)

    def restore_backup(self, backup_path):
        """Replace the current database with a backup. Returns True on success."""
        if not os.path.isfile(backup_path):
            log_error("restore", f"Backup not found: {backup_path}")
            return False
        if not backup_path.lower().endswith(".db"):
            log_error("restore", "Only .db backups can be restored")
            return False
        try:
            check = sqlite3.connect(backup_path)
            try:
                result = check.execute("PRAGMA integrity_check").fetchone()
            finally:
                check.close()
            if not result or result[0] != "ok":
                log_error("restore", f"Backup failed integrity check: {backup_path}")
                return False
            self.create_backup()  # safety copy of the current data
            with db_manager.write_lock:
                db_manager.close_all()
                self._copy_database(backup_path, db_manager.db_path)
            db_manager.initialize()
        except (sqlite3.Error, OSError) as exc:
            log_error("restore", str(exc))
            return False
        log_system_event("RESTORE", f"Database restored from {backup_path}")
        return True

    def start_auto_backup(self, interval_seconds=AUTO_BACKUP_INTERVAL_SECONDS):
        """Start periodic automatic backups."""
        with self._lock:
            self._interval = interval_seconds
            self._active = True
            self._schedule()
        log_system_event("AUTO_BACKUP", f"Automatic backup every {interval_seconds} seconds")

    def _schedule(self):
        if self._timer is not None:
            self._timer.cancel()
        self._timer = threading.Timer(self._interval, self._on_timer)
        self._timer.daemon = True
        self._timer.start()

    def _on_timer(self):
        if not self._active:
            return
        self.create_backup()
        with self._lock:
            if self._active:
                self._schedule()

    def stop_auto_backup(self):
        with self._lock:
            self._active = False
            if self._timer is not None:
                self._timer.cancel()
                self._timer = None

    def is_running(self):
        return self._active


backup_service = BackupService()
