"""Data backup, restore and periodic automatic backup service."""
import glob
import os
import sqlite3
import threading
from datetime import datetime

from config.settings import BACKUP_INTERVAL_SECONDS, DB_TIMEOUT, FILE_PATHS
from utils.database import db_manager
from utils.logger import log_error, log_system_event

BACKUP_PATTERN = "library_backup_*.db"


class BackupService:
    """Creates, lists and restores SQLite backups in data/backup."""

    def __init__(self, backup_dir=None):
        self.backup_dir = backup_dir or FILE_PATHS["backup_dir"]
        self._timer = None
        self._running = False
        self._interval = BACKUP_INTERVAL_SECONDS
        self._lock = threading.Lock()

    @staticmethod
    def _copy_database(source, target):
        src = sqlite3.connect(source, timeout=DB_TIMEOUT)
        dst = None
        try:
            dst = sqlite3.connect(target, timeout=DB_TIMEOUT)
            src.backup(dst)
        finally:
            if dst is not None:
                dst.close()
            src.close()

    def create_backup(self):
        """Create a timestamped backup; return its path or None on failure."""
        try:
            os.makedirs(self.backup_dir, exist_ok=True)
            with self._lock:
                stamp = datetime.now().strftime("%Y%m%d_%H%M%S")
                target = os.path.join(self.backup_dir, f"library_backup_{stamp}.db")
                self._copy_database(db_manager.db_path, target)
            log_system_event("BACKUP_CREATED", target)
            return target
        except (OSError, sqlite3.Error) as exc:
            log_error("create_backup", str(exc))
            return None

    def list_backups(self):
        """Return backup file paths, newest first."""
        return sorted(glob.glob(os.path.join(self.backup_dir, BACKUP_PATTERN)), reverse=True)

    @staticmethod
    def _validate_backup(path):
        conn = sqlite3.connect(path, timeout=DB_TIMEOUT)
        try:
            found = conn.execute(
                "SELECT name FROM sqlite_master WHERE type = 'table' AND name = 'user'").fetchone()
        finally:
            conn.close()
        if not found:
            raise sqlite3.DatabaseError("Backup file does not contain the library schema.")

    def restore_backup(self, backup_path):
        """Restore the database from a backup file. A safety backup is made first."""
        try:
            if not backup_path or not os.path.isfile(backup_path):
                raise FileNotFoundError(f"Backup file not found: {backup_path}")
            self._validate_backup(backup_path)
            safety = self.create_backup()
            self._copy_database(backup_path, db_manager.db_path)
            log_system_event("BACKUP_RESTORED", f"source={backup_path} safety_backup={safety}")
            return True
        except (OSError, sqlite3.Error) as exc:
            log_error("restore_backup", str(exc))
            return False

    def _has_backup_today(self):
        prefix = f"library_backup_{datetime.now():%Y%m%d}"
        return any(os.path.basename(p).startswith(prefix) for p in self.list_backups())

    def start_periodic_backup(self, interval_seconds=BACKUP_INTERVAL_SECONDS):
        """Start automatic periodic backups (creates one now if none exists today)."""
        self._interval = interval_seconds
        self._running = True
        if not self._has_backup_today():
            self.create_backup()
        self._schedule()

    def _schedule(self):
        if not self._running:
            return
        self._timer = threading.Timer(self._interval, self._on_timer)
        self._timer.daemon = True
        self._timer.start()

    def _on_timer(self):
        self.create_backup()
        self._schedule()

    def stop_periodic_backup(self):
        self._running = False
        if self._timer is not None:
            self._timer.cancel()


backup_service = BackupService()
