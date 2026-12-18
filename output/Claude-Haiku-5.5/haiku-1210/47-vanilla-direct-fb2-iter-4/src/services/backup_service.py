"""Database backup, restore and periodic automatic backup."""
import os
import sqlite3
import threading
from datetime import datetime

from config.settings import AUTO_BACKUP_INTERVAL_SECONDS, FILE_PATHS, ensure_directories
from utils.database import db_manager, init_database
from utils.logger import log_error, log_system_event

REQUIRED_TABLES = {"user", "book", "user_book"}
BACKUP_PREFIX = "library_backup_"


class BackupService:
    def __init__(self):
        self._lock = threading.Lock()
        self._timer = None
        self._running = False
        self.interval = AUTO_BACKUP_INTERVAL_SECONDS

    def backup_database(self):
        """Copy the database to data/backup/library_backup_<timestamp>.db. Returns path or None."""
        ensure_directories()
        stamp = datetime.now().strftime("%Y%m%d_%H%M%S")
        dest = os.path.join(FILE_PATHS["backup_dir"], f"{BACKUP_PREFIX}{stamp}.db")
        src = dst = None
        try:
            src = sqlite3.connect(db_manager.db_path, timeout=10)
            dst = sqlite3.connect(dest)
            src.backup(dst)
            log_system_event("BACKUP", f"Database backed up to {dest}")
            return dest
        except (sqlite3.Error, OSError) as exc:
            log_error("BACKUP", str(exc))
            return None
        finally:
            for conn in (src, dst):
                if conn is not None:
                    conn.close()

    def _is_valid_backup(self, path):
        conn = None
        try:
            conn = sqlite3.connect(path, timeout=5)
            names = {row[0] for row in conn.execute("SELECT name FROM sqlite_master WHERE type = 'table'")}
            return REQUIRED_TABLES.issubset(names)
        except (sqlite3.Error, OSError) as exc:
            log_error("RESTORE", f"Invalid backup file {path}: {exc}")
            return False
        finally:
            if conn is not None:
                conn.close()

    def restore_database(self, backup_path):
        """Restore the database from a backup file. Returns True on success."""
        if not backup_path or not os.path.isfile(backup_path):
            log_error("RESTORE", f"Backup file not found: {backup_path}")
            return False
        if not self._is_valid_backup(backup_path):
            return False
        src = dst = None
        try:
            self.backup_database()  # safety copy of the current data
            db_manager.close_all()
            src = sqlite3.connect(backup_path, timeout=10)
            dst = sqlite3.connect(db_manager.db_path, timeout=10)
            src.backup(dst)
            log_system_event("RESTORE", f"Database restored from {backup_path}")
            init_database()
            return True
        except PermissionError as exc:
            log_error("RESTORE", f"Permission denied: {exc}")
            return False
        except (sqlite3.Error, OSError) as exc:
            log_error("RESTORE", str(exc))
            return False
        finally:
            for conn in (src, dst):
                if conn is not None:
                    conn.close()

    def list_backups(self):
        """Backup files, newest first."""
        try:
            directory = FILE_PATHS["backup_dir"]
            files = [name for name in os.listdir(directory)
                     if name.startswith(BACKUP_PREFIX) and name.endswith((".db", ".sql"))]
        except OSError:
            return []
        return [os.path.join(FILE_PATHS["backup_dir"], name) for name in sorted(files, reverse=True)]

    def _schedule(self):
        with self._lock:
            if not self._running:
                return
            self._timer = threading.Timer(self.interval, self._tick)
            self._timer.daemon = True
            self._timer.start()

    def _tick(self):
        self.backup_database()
        self._schedule()

    def start_auto_backup(self, interval=None):
        """Start periodic automatic backups in a daemon timer thread."""
        with self._lock:
            if self._running:
                return True
            self._running = True
        if interval:
            self.interval = interval
        self._schedule()
        log_system_event("AUTO_BACKUP", f"Automatic backup scheduled every {self.interval} seconds")
        return True

    def stop_auto_backup(self):
        with self._lock:
            self._running = False
            if self._timer is not None:
                self._timer.cancel()
                self._timer = None


backup_service = BackupService()
