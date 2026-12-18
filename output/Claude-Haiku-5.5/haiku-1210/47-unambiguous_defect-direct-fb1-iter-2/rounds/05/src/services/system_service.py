"""System-level services: backups and recovery, periodic auto-backup and system information."""
import os
import platform
import sqlite3
import threading
import time
from datetime import datetime

from config.settings import BACKUP_INTERVAL_HOURS, CHART_RETENTION_DAYS, FILE_PATHS
from utils.database import db_manager, init_database
from utils.logger import log_error, log_system_event

BACKUP_PREFIX = "library_backup_"
SQLITE_HEADER = b"SQLite format 3\x00"


class SystemService:
    def __init__(self):
        self._stop_event = threading.Event()
        self._thread = None
        self._thread_lock = threading.Lock()

    @staticmethod
    def _copy_database(source, target):
        src = sqlite3.connect(source)
        dst = None
        try:
            dst = sqlite3.connect(target)
            src.backup(dst)
        finally:
            if dst is not None:
                dst.close()
            src.close()

    def backup_database(self):
        """Create a timestamped backup in data/backup. Returns the file path or None."""
        try:
            os.makedirs(FILE_PATHS["backup_dir"], exist_ok=True)
            stamp = datetime.now().strftime("%Y%m%d_%H%M%S")
            target = os.path.join(FILE_PATHS["backup_dir"], f"{BACKUP_PREFIX}{stamp}.db")
            self._copy_database(db_manager.db_path, target)
            log_system_event("BACKUP", f"database backup created: {target}")
            return target
        except (OSError, sqlite3.Error) as exc:
            log_error("BACKUP", str(exc))
            return None

    def list_backups(self):
        folder = FILE_PATHS["backup_dir"]
        try:
            names = [n for n in os.listdir(folder) if n.startswith(BACKUP_PREFIX) and n.endswith(".db")]
        except OSError:
            return []
        return [os.path.join(folder, name) for name in sorted(names)]

    def restore_database(self, backup_path):
        """Restore the database from a backup file. A safety copy is made first.

        Returns (True, message) on success, (False, message) on database errors,
        and False when the backup file is missing or is not a valid SQLite file.
        """
        path = (backup_path or "").strip().strip('"').strip("'")
        if not path:
            print("[ERROR] No backup file was specified.")
            return False
        if not os.path.isabs(path) and not os.path.isfile(path):
            candidate = os.path.join(FILE_PATHS["backup_dir"], path)
            if os.path.isfile(candidate):
                path = candidate
        if not os.path.isfile(path):
            print("[ERROR] Backup file not found.")
            return False
        try:
            with open(path, "rb") as handle:
                header = handle.read(16)
        except OSError as exc:
            log_error("RESTORE", str(exc))
            print("[ERROR] The backup file could not be read.")
            return False
        if header != SQLITE_HEADER:
            print("[ERROR] The selected file is not a valid SQLite backup.")
            return False
        try:
            safety = self.backup_database()
            db_manager.close_all()
            self._copy_database(path, db_manager.db_path)
            init_database(verbose=False)
            log_system_event("RESTORE", f"database restored from {path}")
            return True, (f"Database restored from {os.path.basename(path)}. "
                          f"Safety copy: {safety or 'could not be created'}.")
        except (OSError, sqlite3.Error) as exc:
            log_error("RESTORE", str(exc))
            return False, "Restore failed. The current database was left unchanged where possible."

    def _auto_backup_loop(self, interval_seconds, run_immediately):
        if run_immediately:
            self.backup_database()
        while not self._stop_event.wait(interval_seconds):
            self.backup_database()

    def start_auto_backup(self, interval_hours=None, run_immediately=True):
        """Start a daemon thread that backs up the database periodically."""
        with self._thread_lock:
            if self._thread is not None and self._thread.is_alive():
                return
            interval = (interval_hours or BACKUP_INTERVAL_HOURS) * 3600
            self._stop_event.clear()
            self._thread = threading.Thread(
                target=self._auto_backup_loop,
                args=(interval, run_immediately),
                name="auto-backup",
                daemon=True,
            )
            self._thread.start()
            log_system_event("AUTO_BACKUP", f"started, interval={interval} seconds")

    def stop_auto_backup(self):
        self._stop_event.set()

    def clean_old_charts(self, days=None):
        """Delete PNG charts older than the retention period. Returns the number removed."""
        folder = FILE_PATHS["chart_dir"]
        cutoff = time.time() - (days or CHART_RETENTION_DAYS) * 86400
        removed = 0
        try:
            for name in os.listdir(folder):
                path = os.path.join(folder, name)
                if name.lower().endswith(".png") and os.path.getmtime(path) < cutoff:
                    os.remove(path)
                    removed += 1
        except OSError as exc:
            log_error("CLEAN_CHARTS", str(exc))
        return removed

    def get_system_info(self):
        return {
            "Database mode": "SQLite",
            "Database file": db_manager.db_path,
            "Connection": "OK" if db_manager.test_connection() else "FAILED",
            "Log file": FILE_PATHS["log_file"],
            "Chart directory": FILE_PATHS["chart_dir"],
            "Backup directory": FILE_PATHS["backup_dir"],
            "Backups available": len(self.list_backups()),
            "Auto-backup interval": f"every {BACKUP_INTERVAL_HOURS} hour(s)",
            "Python version": platform.python_version(),
        }


system_service = SystemService()
