"""Database backup, restore and periodic automatic backup."""
import glob
import os
import sqlite3
import threading
from datetime import datetime

from config.settings import BACKUP_INTERVAL_HOURS, FILE_PATHS
from utils.database import DatabaseError, db_manager
from utils.logger import log_error, log_system_event


class BackupManager:
    """Creates library_backup_*.db copies in data/backup and restores them."""

    BACKUP_GLOB = "library_backup_*.db"

    def __init__(self):
        self._stop_event = threading.Event()
        self._thread = None

    def create_backup(self):
        """Copy the live database to the backup directory. Returns the path or None."""
        try:
            os.makedirs(FILE_PATHS["backup_dir"], exist_ok=True)
            name = f"library_backup_{datetime.now():%Y%m%d_%H%M%S_%f}.db"
            target = os.path.join(FILE_PATHS["backup_dir"], name)
            source = sqlite3.connect(db_manager.db_path)
            try:
                dest = sqlite3.connect(target)
                try:
                    source.backup(dest)
                finally:
                    dest.close()
            finally:
                source.close()
            log_system_event("backup_created", target)
            return target
        except (sqlite3.Error, OSError) as exc:
            log_error("create_backup", str(exc))
            return None

    @staticmethod
    def _is_valid_sqlite(path):
        conn = None
        try:
            conn = sqlite3.connect(path)
            result = conn.execute("PRAGMA quick_check").fetchone()
            return bool(result) and result[0] == "ok"
        except sqlite3.Error as exc:
            log_error("validate_backup", f"{path}: {exc}")
            return False
        finally:
            if conn is not None:
                conn.close()

    def restore_backup(self, path):
        """Restore the database from a backup file. A safety backup is taken first."""
        if not path or not os.path.isfile(path):
            log_error("restore_backup", f"backup file not found: {path}")
            return False
        if not self._is_valid_sqlite(path):
            return False
        if self.create_backup() is None:
            log_error("restore_backup", "safety backup failed; restore aborted")
            return False
        source = dest = None
        try:
            source = sqlite3.connect(path)
            dest = sqlite3.connect(db_manager.db_path)
            source.backup(dest)
        except (sqlite3.Error, OSError) as exc:
            log_error("restore_backup", str(exc))
            return False
        finally:
            if source is not None:
                source.close()
            if dest is not None:
                dest.close()
        try:
            db_manager.create_tables()
        except DatabaseError as exc:
            log_error("restore_backup", f"schema check failed: {exc}")
            return False
        log_system_event("backup_restored", path)
        return True

    def list_backups(self):
        pattern = os.path.join(FILE_PATHS["backup_dir"], self.BACKUP_GLOB)
        return sorted(glob.glob(pattern), reverse=True)

    def _loop(self, interval_seconds):
        while not self._stop_event.wait(interval_seconds):
            self.create_backup()

    def start_periodic_backup(self, interval_hours=BACKUP_INTERVAL_HOURS):
        """Start a daemon thread that backs up the database periodically."""
        if self._thread is not None and self._thread.is_alive():
            return
        self._stop_event.clear()
        self._thread = threading.Thread(
            target=self._loop,
            args=(interval_hours * 3600,),
            name="periodic-backup",
            daemon=True,
        )
        self._thread.start()
        log_system_event("backup_scheduler", f"periodic backup every {interval_hours} hour(s)")

    def stop_periodic_backup(self):
        self._stop_event.set()


backup_manager = BackupManager()
