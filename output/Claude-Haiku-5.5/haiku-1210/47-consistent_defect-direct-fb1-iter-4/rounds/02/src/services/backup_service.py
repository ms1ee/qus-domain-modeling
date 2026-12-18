"""Database backup, restore and periodic automatic backups."""
import glob
import os
import sqlite3
import threading
from datetime import datetime

from config.settings import AUTO_BACKUP_INTERVAL_HOURS, FILE_PATHS, ensure_directories
from services.auth_service import auth_service
from utils.database import db_manager
from utils.logger import log_error, log_operation, log_system_event

BACKUP_PREFIX = "library_backup_"
BACKUP_SUFFIX = ".db"
REQUIRED_TABLES = {"user", "book", "user_book"}


class BackupService:
    def __init__(self):
        self._lock = threading.Lock()
        self._timer = None
        self._interval_seconds = None
        self._running = False

    @staticmethod
    def _copy_database(source, target):
        src = dst = None
        try:
            src = sqlite3.connect(source, timeout=10)
            dst = sqlite3.connect(target)
            src.backup(dst)
            return True
        except (sqlite3.Error, OSError) as exc:
            log_error("BACKUP", f"copy {source} -> {target} failed: {exc}")
            return False
        finally:
            for conn in (dst, src):
                if conn is not None:
                    try:
                        conn.close()
                    except sqlite3.Error:
                        pass

    @staticmethod
    def _remove_quietly(path):
        try:
            if os.path.exists(path):
                os.remove(path)
        except OSError:
            pass

    def backup_database(self):
        """Create a timestamped backup in data/backup. Returns the file path, or None."""
        ensure_directories()
        stamp = datetime.now().strftime("%Y%m%d_%H%M%S")
        path = os.path.join(FILE_PATHS["backup_dir"], f"{BACKUP_PREFIX}{stamp}{BACKUP_SUFFIX}")
        counter = 1
        while os.path.exists(path):
            path = os.path.join(FILE_PATHS["backup_dir"], f"{BACKUP_PREFIX}{stamp}_{counter}{BACKUP_SUFFIX}")
            counter += 1
        if self._copy_database(db_manager.db_path, path):
            log_system_event("BACKUP", f"backup created: {path}")
            return path
        self._remove_quietly(path)
        return None

    def is_valid_backup(self, path):
        """Check that the file is a SQLite database containing the library tables."""
        if not path or not os.path.isfile(path):
            return False
        conn = None
        try:
            conn = sqlite3.connect(path)
            rows = conn.execute("SELECT name FROM sqlite_master WHERE type = 'table'").fetchall()
        except sqlite3.Error:
            return False
        finally:
            if conn is not None:
                conn.close()
        names = {row[0] for row in rows}
        return REQUIRED_TABLES.issubset(names)

    def restore_database(self, backup_path):
        """Replace the current database with a backup. A safety backup is taken first."""
        if not self.is_valid_backup(backup_path):
            log_error("RESTORE", f"invalid or missing backup file: {backup_path}")
            return False
        safety = self.backup_database()
        if safety is None:
            log_error("RESTORE", "could not create a safety backup; restore aborted")
            return False
        db_manager.close_all()
        ok = self._copy_database(backup_path, db_manager.db_path)
        db_manager.close_all()
        if ok:
            log_operation("RESTORE", auth_service.current_actor(), f"restored database from {backup_path}")
        return ok

    def list_backups(self):
        pattern = os.path.join(FILE_PATHS["backup_dir"], f"{BACKUP_PREFIX}*{BACKUP_SUFFIX}")
        try:
            files = glob.glob(pattern)
        except OSError:
            return []
        return sorted(files, reverse=True)

    def start_auto_backup(self, interval_hours=AUTO_BACKUP_INTERVAL_HOURS):
        with self._lock:
            if self._running:
                return
            self._interval_seconds = max(1, int(interval_hours * 3600))
            self._running = True
            self._schedule_locked()
        log_system_event("AUTO_BACKUP", f"started (every {interval_hours} hour(s))")

    def _schedule_locked(self):
        self._timer = threading.Timer(self._interval_seconds, self._on_timer)
        self._timer.daemon = True
        self._timer.start()

    def _on_timer(self):
        try:
            self.backup_database()
        except Exception as exc:  # background thread must never die silently
            log_error("AUTO_BACKUP", f"automatic backup failed: {exc}")
        with self._lock:
            if self._running:
                self._schedule_locked()

    def stop_auto_backup(self):
        with self._lock:
            self._running = False
            if self._timer is not None:
                self._timer.cancel()
                self._timer = None

    def is_running(self):
        return self._running


backup_service = BackupService()
