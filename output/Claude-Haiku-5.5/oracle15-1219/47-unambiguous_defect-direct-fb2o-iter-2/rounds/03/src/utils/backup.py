"""Data backup and recovery for the SQLite database."""
import os
import sqlite3
import threading
from datetime import datetime

from config.settings import BACKUP_INTERVAL_SECONDS, FILE_PATHS
from utils.database import db_manager
from utils.logger import log_error, log_system_event

BACKUP_PREFIX = "library_backup_"


class BackupManager:
    def __init__(self):
        self.backup_dir = FILE_PATHS["backup_dir"]
        self._timer = None
        self._running = False
        self._lock = threading.Lock()

    def create_backup(self):
        """Create a timestamped backup file. Returns the path, or None on failure."""
        src = dst = None
        try:
            os.makedirs(self.backup_dir, exist_ok=True)
            stamp = datetime.now().strftime("%Y%m%d_%H%M%S_%f")
            path = os.path.join(self.backup_dir, f"{BACKUP_PREFIX}{stamp}.db")
            src = sqlite3.connect(db_manager.db_path, timeout=10)
            dst = sqlite3.connect(path)
            src.backup(dst)
            log_system_event("backup", f"created {path}")
            return path
        except (OSError, sqlite3.Error) as exc:
            log_error("backup", str(exc))
            return None
        finally:
            for conn in (dst, src):
                if conn is not None:
                    conn.close()

    def restore_backup(self, path):
        """Restore the database from a backup file. Returns True on success."""
        if not path or not os.path.isfile(path):
            log_error("restore", "backup file not found")
            return False
        src = dst = None
        try:
            db_manager.close_all()
            src = sqlite3.connect(path)
            dst = sqlite3.connect(db_manager.db_path)
            src.backup(dst)
            log_system_event("restore", f"restored from {path}")
            return True
        except (OSError, sqlite3.Error) as exc:
            log_error("restore", str(exc))
            return False
        finally:
            for conn in (dst, src):
                if conn is not None:
                    conn.close()

    def list_backups(self):
        """Return the backup file names sorted from newest to oldest."""
        try:
            names = [n for n in os.listdir(self.backup_dir) if n.startswith(BACKUP_PREFIX)]
        except OSError:
            return []
        return sorted(names, reverse=True)

    def start_auto_backup(self, interval_seconds=BACKUP_INTERVAL_SECONDS):
        """Start periodic automatic backups in a background timer."""
        with self._lock:
            self._running = True
        self._schedule(interval_seconds)
        log_system_event("auto_backup", f"started with interval {interval_seconds}s")

    def _schedule(self, interval_seconds):
        with self._lock:
            if not self._running:
                return
            self._timer = threading.Timer(interval_seconds, self._run, args=(interval_seconds,))
            self._timer.daemon = True
            self._timer.start()

    def _run(self, interval_seconds):
        if not self._running:
            return
        self.create_backup()
        self._schedule(interval_seconds)

    def stop_auto_backup(self):
        with self._lock:
            self._running = False
            if self._timer is not None:
                self._timer.cancel()
                self._timer = None


backup_manager = BackupManager()
