"""Database backup, restore and periodic automatic backups (data/backup)."""
import datetime
import glob
import os
import sqlite3
import threading

from config.settings import BACKUP_INTERVAL_HOURS, FILE_PATHS
from utils.database import db_manager
from utils.logger import log_error, log_system_event

SQLITE_HEADER = b"SQLite format 3\x00"


class BackupService:
    """Creates and restores SQLite backups and runs a periodic backup thread."""

    def __init__(self) -> None:
        self._stop_event = threading.Event()
        self._thread: threading.Thread | None = None
        self._lock = threading.Lock()

    @staticmethod
    def _backup_dir() -> str:
        os.makedirs(FILE_PATHS["backup_dir"], exist_ok=True)
        return FILE_PATHS["backup_dir"]

    def create_backup(self) -> str | None:
        """Copy the live database to data/backup/library_backup_<timestamp>.db."""
        source = db_manager.db_path
        if not os.path.exists(source):
            log_error("backup", f"Database file not found: {source}")
            return None
        stamp = datetime.datetime.now().strftime("%Y%m%d_%H%M%S")
        target = os.path.join(self._backup_dir(), f"library_backup_{stamp}.db")
        src_conn = dst_conn = None
        try:
            src_conn = sqlite3.connect(source, timeout=10)
            dst_conn = sqlite3.connect(target)
            src_conn.backup(dst_conn)
        except (sqlite3.Error, OSError) as exc:
            log_error("backup", str(exc))
            return None
        finally:
            for conn in (src_conn, dst_conn):
                if conn is not None:
                    conn.close()
        log_system_event("backup_created", target)
        return target

    def list_backups(self) -> list[str]:
        pattern = os.path.join(FILE_PATHS["backup_dir"], "library_backup_*.db")
        return sorted(glob.glob(pattern))

    def restore_backup(self, backup_path) -> bool:
        """Restore the live database from a backup file. A safety backup is taken first."""
        path = str(backup_path or "")
        if not os.path.isfile(path):
            log_error("restore", f"Backup file not found: {path}")
            return False
        try:
            with open(path, "rb") as handle:
                if handle.read(len(SQLITE_HEADER)) != SQLITE_HEADER:
                    log_error("restore", f"Not a valid SQLite backup: {path}")
                    return False
        except OSError as exc:
            log_error("restore", str(exc))
            return False

        self.create_backup()  # safety snapshot of the current data
        src_conn = dst_conn = None
        try:
            src_conn = sqlite3.connect(path, timeout=10)
            dst_conn = sqlite3.connect(db_manager.db_path, timeout=10)
            src_conn.backup(dst_conn)
        except (sqlite3.Error, OSError) as exc:
            log_error("restore", str(exc))
            return False
        finally:
            for conn in (src_conn, dst_conn):
                if conn is not None:
                    conn.close()
        log_system_event("restore", f"Database restored from {path}")
        return True

    def start_periodic_backup(self, interval_hours: float = BACKUP_INTERVAL_HOURS) -> None:
        """Start a daemon thread that creates a backup every interval_hours."""
        with self._lock:
            if self._thread is not None and self._thread.is_alive():
                return
            self._stop_event.clear()
            self._thread = threading.Thread(
                target=self._run_periodic, args=(float(interval_hours),),
                name="periodic-backup", daemon=True)
            self._thread.start()

    def _run_periodic(self, interval_hours: float) -> None:
        interval_seconds = max(60.0, interval_hours * 3600.0)
        while not self._stop_event.wait(interval_seconds):
            self.create_backup()

    def stop(self) -> None:
        self._stop_event.set()


backup_service = BackupService()
