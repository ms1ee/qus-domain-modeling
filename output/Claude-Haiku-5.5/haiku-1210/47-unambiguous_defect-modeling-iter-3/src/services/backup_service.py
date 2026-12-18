"""Database backup, restore and periodic automatic backups."""
import os
import sqlite3
import threading
from datetime import datetime

from config.settings import BACKUP_DIR, BACKUP_INTERVAL_SECONDS
from utils.database import db_manager
from utils.logger import log_error, log_operation, log_system_event

SQLITE_HEADER = b"SQLite format 3\x00"


class BackupService:
    def __init__(self) -> None:
        self._stop_event = threading.Event()
        self._thread = None
        self._lock = threading.Lock()

    def create_backup(self):
        """Copy the live database into data/backup; returns the backup path or None."""
        try:
            os.makedirs(BACKUP_DIR, exist_ok=True)
            path = os.path.join(BACKUP_DIR, f"library_backup_{datetime.now():%Y%m%d_%H%M%S}.db")
            source = sqlite3.connect(db_manager.db_path, timeout=10)
            try:
                target = sqlite3.connect(path)
                try:
                    source.backup(target)
                finally:
                    target.close()
            finally:
                source.close()
            log_system_event("backup created", path)
            return path
        except (OSError, sqlite3.Error) as exc:
            log_error("create backup", str(exc))
            return None

    def restore_backup(self, backup_path):
        path = (backup_path or "").strip().strip('"').strip("'")
        if not path or not os.path.isfile(path):
            return False, f"Backup file not found: {path or '(empty path)'}"
        try:
            with open(path, "rb") as handle:
                header = handle.read(16)
            if header != SQLITE_HEADER:
                return False, "The selected file is not a valid SQLite database backup."
            check = sqlite3.connect(path)
            try:
                result = check.execute("PRAGMA integrity_check").fetchone()
            finally:
                check.close()
            if not result or result[0] != "ok":
                return False, "The backup file failed the integrity check and was not restored."
            safety = self.create_backup()
            db_manager.close_all()
            source = sqlite3.connect(path)
            target = sqlite3.connect(db_manager.db_path)
            try:
                source.backup(target)
            finally:
                source.close()
                target.close()
            from utils.database import init_database
            init_database()
            log_operation("restore backup", "system", f"source={path}")
            return True, (f"Database restored from {os.path.basename(path)}. "
                          f"Safety snapshot: {safety or 'could not be created'}.")
        except (OSError, sqlite3.Error) as exc:
            log_error("restore backup", str(exc))
            return False, "Restore failed. The current database was left as it was where possible."

    def list_backups(self):
        try:
            names = sorted(os.listdir(BACKUP_DIR))
        except OSError:
            return []
        return [os.path.join(BACKUP_DIR, name) for name in names
                if name.startswith("library_backup_") and name.endswith((".db", ".sql"))]

    def start_auto_backup(self, interval=BACKUP_INTERVAL_SECONDS) -> bool:
        with self._lock:
            if self._thread is not None and self._thread.is_alive():
                return False
            self._stop_event.clear()
            self._thread = threading.Thread(target=self._loop, args=(interval,),
                                            name="auto-backup", daemon=True)
            self._thread.start()
        log_system_event("auto backup started", f"interval_seconds={interval}")
        return True

    def _loop(self, interval) -> None:
        while not self._stop_event.wait(interval):
            self.create_backup()

    def stop_auto_backup(self) -> None:
        self._stop_event.set()

    def is_auto_backup_running(self) -> bool:
        return self._thread is not None and self._thread.is_alive()


backup_service = BackupService()
