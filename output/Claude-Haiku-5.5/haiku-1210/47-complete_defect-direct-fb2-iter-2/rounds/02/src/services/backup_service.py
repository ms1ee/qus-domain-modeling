"""Database backup, recovery and periodic automatic backups."""
import os
import sqlite3
import threading
from datetime import datetime

from config.settings import BACKUP_INTERVAL_HOURS, FILE_PATHS
from utils.database import DB_ERRORS, db_manager
from utils.logger import log_error, log_system_event

SQLITE_HEADER = b"SQLite format 3\x00"
BACKUP_PREFIX = "library_backup_"
REQUIRED_TABLES = {"user", "book", "user_book"}


class BackupService:
    def __init__(self):
        self._stop_event = threading.Event()
        self._thread = None
        self._lock = threading.Lock()

    def _copy_database(self, src_path, dst_path):
        src = sqlite3.connect(src_path, timeout=10)
        dst = sqlite3.connect(dst_path, timeout=10)
        try:
            src.backup(dst)
        finally:
            dst.close()
            src.close()

    def backup_database(self):
        """Create a timestamped backup in data/backup. Returns (success, message)."""
        try:
            backup_dir = FILE_PATHS["backup_dir"]
            os.makedirs(backup_dir, exist_ok=True)
            stamp = datetime.now().strftime("%Y%m%d_%H%M%S_%f")
            path = os.path.join(backup_dir, f"{BACKUP_PREFIX}{stamp}.db")
            self._copy_database(db_manager.db_path, path)
        except (OSError, sqlite3.Error) as exc:
            log_error("BACKUP", str(exc))
            return False, "Backup failed. Check disk space and folder permissions."
        log_system_event("BACKUP_CREATED", path)
        return True, f"Backup created: {path}"

    def list_backups(self):
        try:
            names = [
                name for name in os.listdir(FILE_PATHS["backup_dir"])
                if name.startswith(BACKUP_PREFIX) and name.endswith(".db")
            ]
        except OSError:
            return []
        return sorted(names)

    def _resolve_backup(self, name_or_path):
        candidate = os.path.join(FILE_PATHS["backup_dir"], name_or_path)
        if os.path.isfile(candidate):
            return candidate
        if os.path.isfile(name_or_path):
            return os.path.abspath(name_or_path)
        return None

    def restore_database(self, name_or_path):
        """Restore the live database from a backup file. Returns (success, message)."""
        path = self._resolve_backup(name_or_path)
        if path is None:
            return False, "Backup file not found."
        try:
            with open(path, "rb") as handle:
                header = handle.read(16)
            if header != SQLITE_HEADER:
                return False, "The selected file is not a valid SQLite backup."
            check = sqlite3.connect(path)
            try:
                tables = {row[0] for row in check.execute("SELECT name FROM sqlite_master WHERE type = 'table'")}
            finally:
                check.close()
            missing = REQUIRED_TABLES - tables
            if missing:
                return False, f"Backup is missing required tables: {', '.join(sorted(missing))}."

            safety_ok, safety_msg = self.backup_database()
            if not safety_ok:
                return False, "Could not create a safety backup before restoring; restore cancelled."

            self._copy_database(path, db_manager.db_path)
            db_manager.ensure_schema()
        except (OSError, sqlite3.Error, *DB_ERRORS) as exc:
            log_error("RESTORE", str(exc))
            return False, "Restore failed. The current database may be unchanged; check the log for details."
        log_system_event("RESTORE", f"database restored from {path}")
        return True, f"Database restored from {os.path.basename(path)}. ({safety_msg})"

    def _run_periodic(self, interval_seconds):
        while not self._stop_event.wait(interval_seconds):
            self.backup_database()

    def start_periodic_backup(self, interval_hours=BACKUP_INTERVAL_HOURS):
        with self._lock:
            if self._thread is not None and self._thread.is_alive():
                return
            self._stop_event.clear()
            self._thread = threading.Thread(
                target=self._run_periodic,
                args=(interval_hours * 3600,),
                name="periodic-backup",
                daemon=True,
            )
            self._thread.start()
        log_system_event("PERIODIC_BACKUP", f"started, interval={interval_hours}h")

    def stop_periodic_backup(self):
        self._stop_event.set()


backup_service = BackupService()
