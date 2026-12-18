"""Data backup and recovery using SQLite's online backup API, with periodic scheduling."""

import os
import sqlite3
import threading
from datetime import datetime
from typing import List, Optional

from config.settings import BACKUP_INTERVAL_SECONDS, FILE_PATHS
from utils.database import db_manager, init_database
from utils.logger import log_error, log_system_event

BACKUP_PREFIX = "library_backup_"
BACKUP_EXT = ".db"
REQUIRED_TABLES = {"user", "book", "user_book"}


class BackupService:
    """Creates, lists and restores database backups in data/backup."""

    def __init__(self) -> None:
        self._stop_event = threading.Event()
        self._thread: Optional[threading.Thread] = None
        self._thread_lock = threading.Lock()

    @staticmethod
    def _copy(source_path: str, target_path: str) -> bool:
        src = dst = None
        try:
            src = sqlite3.connect(source_path, timeout=10)
            dst = sqlite3.connect(target_path)
            src.backup(dst)
            return True
        except (sqlite3.Error, OSError) as exc:
            log_error("BACKUP", f"{exc} (source={source_path}, target={target_path})")
            return False
        finally:
            for conn in (src, dst):
                if conn is not None:
                    try:
                        conn.close()
                    except sqlite3.Error:
                        pass

    def backup_database(self) -> Optional[str]:
        """Create a timestamped backup. Returns the backup file path or None on failure."""
        try:
            os.makedirs(FILE_PATHS["backup"], exist_ok=True)
        except OSError as exc:
            log_error("BACKUP", str(exc))
            return None
        stamp = datetime.now().strftime("%Y%m%d_%H%M%S_%f")
        target = os.path.join(FILE_PATHS["backup"], f"{BACKUP_PREFIX}{stamp}{BACKUP_EXT}")
        with db_manager.get_lock():
            ok = self._copy(db_manager.db_path, target)
        if not ok:
            return None
        log_system_event("BACKUP_CREATED", target)
        return target

    def _is_valid_backup(self, path: str) -> bool:
        conn = None
        try:
            conn = sqlite3.connect(path, timeout=5)
            tables = {row[0] for row in conn.execute("SELECT name FROM sqlite_master WHERE type = 'table'")}
            return REQUIRED_TABLES.issubset(tables)
        except sqlite3.Error as exc:
            log_error("RESTORE_VALIDATE", str(exc))
            return False
        finally:
            if conn is not None:
                conn.close()

    def restore_database(self, backup_path: str) -> bool:
        """Replace the current database with a backup file. A safety backup is taken first."""
        if not backup_path or not os.path.isfile(backup_path):
            log_error("RESTORE", f"Backup file not found: {backup_path}")
            return False
        if not self._is_valid_backup(backup_path):
            log_error("RESTORE", f"Invalid backup file: {backup_path}")
            return False
        self.backup_database()
        with db_manager.get_lock():
            db_manager.db_path = db_manager.db_path  # closes pooled connections
            ok = self._copy(backup_path, db_manager.db_path)
        if ok:
            init_database(verbose=False)
            log_system_event("BACKUP_RESTORED", backup_path)
        return ok

    def list_backups(self) -> List[str]:
        try:
            names = [
                name for name in os.listdir(FILE_PATHS["backup"])
                if name.startswith(BACKUP_PREFIX) and name.endswith(BACKUP_EXT)
            ]
        except OSError as exc:
            log_error("BACKUP_LIST", str(exc))
            return []
        return sorted(os.path.join(FILE_PATHS["backup"], name) for name in names)

    def start_periodic_backup(self, interval_seconds: int = BACKUP_INTERVAL_SECONDS) -> bool:
        """Start a background thread that backs up the database periodically."""
        with self._thread_lock:
            if self._thread is not None and self._thread.is_alive():
                return False
            self._stop_event.clear()
            self._thread = threading.Thread(
                target=self._run_loop, args=(interval_seconds,), name="periodic-backup", daemon=True
            )
            self._thread.start()
        log_system_event("BACKUP_SCHEDULED", f"Periodic backup every {interval_seconds} seconds")
        return True

    def _run_loop(self, interval_seconds: int) -> None:
        while not self._stop_event.wait(interval_seconds):
            try:
                self.backup_database()
            except Exception as exc:  # keep the scheduler alive
                log_error("BACKUP_SCHEDULER", repr(exc))

    def stop_periodic_backup(self) -> None:
        self._stop_event.set()


backup_service = BackupService()
