"""Database backup, restore and periodic automatic backup."""
import datetime as dt
import os
import sqlite3
import threading

from config.settings import BACKUP_INTERVAL_SECONDS, BACKUP_KEEP_COUNT, DB_TIMEOUT, FILE_PATHS, ensure_directories
from utils.database import db_manager, init_database
from utils.logger import log_error, log_operation, log_system_event

BACKUP_PREFIX = "library_backup_"
REQUIRED_TABLES = {"user", "book", "user_book"}


class BackupService:
    def __init__(self) -> None:
        self._stop_event = threading.Event()
        self._thread: threading.Thread | None = None
        self._lock = threading.Lock()

    @staticmethod
    def _copy_database(source_path: str, target_path: str) -> None:
        source = sqlite3.connect(source_path, timeout=DB_TIMEOUT)
        try:
            target = sqlite3.connect(target_path)
            try:
                source.backup(target)
            finally:
                target.close()
        finally:
            source.close()

    def list_backups(self) -> list[str]:
        folder = FILE_PATHS["backup_dir"]
        if not os.path.isdir(folder):
            return []
        names = [n for n in os.listdir(folder) if n.startswith(BACKUP_PREFIX) and n.endswith(".db")]
        return [os.path.join(folder, n) for n in sorted(names)]

    def cleanup_old_backups(self, keep: int = BACKUP_KEEP_COUNT) -> None:
        files = self.list_backups()
        for old in files[:-keep] if keep > 0 else files:
            try:
                os.remove(old)
            except OSError as exc:
                log_error("BACKUP_CLEANUP", f"{old}: {exc!r}")

    def create_backup(self) -> str | None:
        try:
            ensure_directories()
            stamp = dt.datetime.now().strftime("%Y%m%d_%H%M%S")
            destination = os.path.join(FILE_PATHS["backup_dir"], f"{BACKUP_PREFIX}{stamp}.db")
            self._copy_database(db_manager.db_path, destination)
            self.cleanup_old_backups()
            log_operation("BACKUP", "system", destination)
            return destination
        except (OSError, sqlite3.Error) as exc:
            log_error("BACKUP", repr(exc))
            return None

    def restore_backup(self, backup_path) -> tuple[bool, str]:
        if not backup_path or not os.path.isfile(backup_path):
            return False, "Backup file not found."
        try:
            check = sqlite3.connect(backup_path)
            try:
                tables = {row[0] for row in check.execute("SELECT name FROM sqlite_master WHERE type = 'table'")}
            finally:
                check.close()
        except sqlite3.Error as exc:
            log_error("RESTORE", f"invalid backup {backup_path}: {exc!r}")
            return False, "The selected file is not a valid SQLite database."
        missing = REQUIRED_TABLES - tables
        if missing:
            return False, f"The backup is missing required table(s): {', '.join(sorted(missing))}."
        safety_copy = self.create_backup()
        db_manager.close_all()
        try:
            self._copy_database(backup_path, db_manager.db_path)
        except (OSError, sqlite3.Error) as exc:
            log_error("RESTORE", repr(exc))
            return False, "Restore failed. The database may be unchanged; see the log for details."
        init_database()
        log_system_event("RESTORE", f"restored from {backup_path}")
        note = os.path.basename(safety_copy) if safety_copy else "not created"
        return True, f"Database restored from {os.path.basename(backup_path)}. Pre-restore copy: {note}."

    def start_periodic_backup(self, interval_seconds: int = BACKUP_INTERVAL_SECONDS) -> bool:
        with self._lock:
            if self._thread is not None and self._thread.is_alive():
                return False
            self._stop_event.clear()
            self._thread = threading.Thread(
                target=self._run_periodic,
                args=(interval_seconds,),
                name="periodic-backup",
                daemon=True,
            )
            self._thread.start()
        log_system_event("PERIODIC_BACKUP", f"started, interval={interval_seconds}s")
        return True

    def _run_periodic(self, interval_seconds: int) -> None:
        while not self._stop_event.wait(interval_seconds):
            try:
                self.create_backup()
            except Exception as exc:  # keep the background thread alive
                log_error("PERIODIC_BACKUP", repr(exc))

    def stop_periodic_backup(self) -> None:
        self._stop_event.set()


backup_service = BackupService()
