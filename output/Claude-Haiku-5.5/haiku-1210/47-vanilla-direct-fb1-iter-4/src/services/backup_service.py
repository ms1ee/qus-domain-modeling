"""Data backup, recovery, and periodic automatic backups."""
import datetime
import os
import sqlite3
import threading
import time

from config import settings
from utils.database import DB_ERRORS, db_manager
from utils.logger import log_error, log_operation, log_system_event

BACKUP_PREFIX = "library_backup_"


def _copy_database(source_path, target_path):
    if not os.path.isfile(source_path):
        raise FileNotFoundError(f"database file not found: {source_path}")
    source = sqlite3.connect(source_path)
    target = sqlite3.connect(target_path)
    try:
        source.backup(target)
    finally:
        target.close()
        source.close()


def list_backups():
    """Return backup file paths sorted from oldest to newest."""
    folder = settings.FILE_PATHS["backup_dir"]
    try:
        if not os.path.isdir(folder):
            return []
        names = [n for n in os.listdir(folder) if n.startswith(BACKUP_PREFIX) and n.endswith(".db")]
    except OSError as exc:
        log_error("list backups", str(exc))
        return []
    return [os.path.join(folder, name) for name in sorted(names)]


def create_backup():
    """Create a timestamped backup of the database. Returns the file path or None."""
    try:
        folder = settings.FILE_PATHS["backup_dir"]
        os.makedirs(folder, exist_ok=True)
        stamp = datetime.datetime.now().strftime("%Y%m%d_%H%M%S_%f")
        target = os.path.join(folder, f"{BACKUP_PREFIX}{stamp}.db")
        _copy_database(db_manager.db_path, target)
        log_operation("backup", "system", f"created {target}")
        return target
    except (OSError, sqlite3.Error) as exc:
        log_error("backup", str(exc))
        return None


def restore_backup(backup_path):
    """Restore the database from a backup file. A safety backup is taken first.
    Returns True on success, False otherwise."""
    if not backup_path or not os.path.isfile(backup_path):
        log_error("restore", f"backup file not found: {backup_path}")
        return False
    try:
        safety = create_backup()
        db_manager.close_all()
        _copy_database(backup_path, db_manager.db_path)
        log_operation("restore", "system", f"restored from {backup_path}; safety copy={safety}")
        return True
    except (OSError, sqlite3.Error) as exc:
        log_error("restore", str(exc))
        return False


class AutoBackupScheduler:
    """Runs backups periodically in a background daemon thread."""

    def __init__(self):
        self._stop = threading.Event()
        self._thread = None
        self.interval_seconds = settings.AUTO_BACKUP_INTERVAL_HOURS * 3600

    def backup_if_due(self, interval_seconds=None):
        interval = interval_seconds or self.interval_seconds
        backups = list_backups()
        if backups:
            try:
                age = time.time() - os.path.getmtime(backups[-1])
                if age < interval:
                    return None
            except OSError as exc:
                log_error("auto backup", str(exc))
        return create_backup()

    def start(self, interval_hours=None):
        if self._thread is not None and self._thread.is_alive():
            return
        if interval_hours is not None:
            self.interval_seconds = interval_hours * 3600
        interval = max(60, self.interval_seconds)
        self.backup_if_due(interval)
        self._stop.clear()
        self._thread = threading.Thread(target=self._run, args=(interval,),
                                        daemon=True, name="auto-backup")
        self._thread.start()
        log_system_event("auto backup", f"scheduled every {interval} seconds")

    def _run(self, interval):
        while not self._stop.wait(interval):
            create_backup()

    def stop(self):
        self._stop.set()


auto_backup_scheduler = AutoBackupScheduler()
