"""Data management: backup/restore, periodic backups, and JSON/CSV import and export."""

import csv
import glob
import json
import os
import sqlite3
import threading
import time

from config.settings import FILE_PATHS
from services.book_service import book_service
from services.user_service import user_service
from utils.database import db_manager
from utils.logger import log_error, log_operation
from utils.validators import clean_text

USER_EXPORT_FIELDS = ["StudentId", "Name", "IsAdmin", "tel", "CreateTime", "UpdateTime"]
BOOK_EXPORT_FIELDS = ["BookName", "BookId", "Auth", "Category", "Publisher", "PublishTime",
                      "NumStorage", "NumCanBorrow", "NumBookinged"]


def _field(record, name):
    """Case-insensitive field lookup in an imported record; returns stripped text."""
    lowered = {str(k).strip().lower(): v for k, v in record.items() if k is not None}
    value = lowered.get(name.lower())
    return "" if value is None else str(value).strip()


def _default_path(kind, extension):
    stamp = time.strftime("%Y%m%d_%H%M%S")
    return os.path.join(FILE_PATHS["export_dir"], f"{kind}_{stamp}.{extension}")


class DataService:
    """Backup, recovery, import and export operations."""

    def __init__(self):
        self._stop_event = threading.Event()
        self._backup_thread = None

    # ----- backup and recovery ---------------------------------------------
    def backup_database(self):
        """Copy the database into data/backup. Returns the backup path or None."""
        try:
            os.makedirs(FILE_PATHS["backup_dir"], exist_ok=True)
            stamp = time.strftime("%Y%m%d_%H%M%S")
            target = os.path.join(FILE_PATHS["backup_dir"], f"library_backup_{stamp}.db")
            source = sqlite3.connect(db_manager.db_path, timeout=10)
            try:
                destination = sqlite3.connect(target)
                try:
                    source.backup(destination)
                finally:
                    destination.close()
            finally:
                source.close()
            log_operation("BACKUP", "system", f"backup created: {target}")
            return target
        except (OSError, sqlite3.Error) as exc:
            log_error("backup_database", str(exc))
            return None

    def list_backups(self):
        pattern = os.path.join(FILE_PATHS["backup_dir"], "library_backup_*.db")
        return sorted(glob.glob(pattern), reverse=True)

    def restore_database(self, backup_path):
        """Replace the current database with a backup file. Returns True on success."""
        path = clean_text(backup_path)
        if not path or not os.path.isfile(path):
            log_error("restore_database", f"backup file not found: {path}")
            return False
        try:
            check = sqlite3.connect(path)
            try:
                tables = check.execute(
                    "SELECT name FROM sqlite_master WHERE type = 'table' AND name = 'user'").fetchall()
            finally:
                check.close()
            if not tables:
                log_error("restore_database", f"not a library backup: {path}")
                return False
            self.backup_database()  # safety copy of the current state
            db_manager.close_all()
            source = sqlite3.connect(path)
            destination = sqlite3.connect(db_manager.db_path)
            try:
                source.backup(destination)
            finally:
                destination.close()
                source.close()
            log_operation("RESTORE", "system", f"database restored from {path}")
            return True
        except (OSError, sqlite3.Error) as exc:
            log_error("restore_database", str(exc))
            return False

    def start_auto_backup(self, interval_seconds):
        """Start a daemon thread that creates a backup every interval_seconds."""
        if self._backup_thread is not None and self._backup_thread.is_alive():
            return
        self._stop_event.clear()

        def _worker():
            while not self._stop_event.wait(interval_seconds):
                self.backup_database()

        self._backup_thread = threading.Thread(target=_worker, name="auto-backup", daemon=True)
        self._backup_thread.start()

    def stop_auto_backup(self):
        self._stop_event.set()

    # ----- export ----------------------------------------------------------
    def _write_records(self, path, records, fields, fmt):
        try:
            os.makedirs(os.path.dirname(os.path.abspath(path)), exist_ok=True)
            if fmt == "csv":
                with open(path, "w", newline="", encoding="utf-8") as handle:
                    writer = csv.DictWriter(handle, fieldnames=fields, extrasaction="ignore")
                    writer.writeheader()
                    writer.writerows(records)
            else:
                with open(path, "w", encoding="utf-8") as handle:
                    json.dump(records, handle, ensure_ascii=False, indent=2, default=str)
            return True
        except (OSError, csv.Error, TypeError, ValueError) as exc:
            log_error("export", f"{path}: {exc}")
            return False

    @staticmethod
    def _format_for(path, default_fmt):
        ext = os.path.splitext(path)[1].lower()
        return ext[1:] if ext in (".csv", ".json") else default_fmt

    def export_users(self, path=None):
        """Export users (without password hashes). Default format CSV. Returns (bool, message)."""
        path = clean_text(path) or _default_path("users", "csv")
        fmt = self._format_for(path, "csv")
        records = user_service.get_all_users()
        if self._write_records(path, records, USER_EXPORT_FIELDS, fmt):
            log_operation("EXPORT_USERS", "system", f"{len(records)} users exported to {path}")
            return True, f"Exported {len(records)} users to {path}."
        return False, "Export failed. Check the path and permissions."

    def export_books(self, path=None):
        """Export books. Default format JSON. Returns (bool, message)."""
        path = clean_text(path) or _default_path("books", "json")
        fmt = self._format_for(path, "json")
        records = book_service.get_all_books()
        if self._write_records(path, records, BOOK_EXPORT_FIELDS, fmt):
            log_operation("EXPORT_BOOKS", "system", f"{len(records)} books exported to {path}")
            return True, f"Exported {len(records)} books to {path}."
        return False, "Export failed. Check the path and permissions."

    # ----- import ----------------------------------------------------------
    def _read_records(self, path):
        """Read records from a JSON or CSV file. Returns list[dict] or None."""
        try:
            ext = os.path.splitext(path)[1].lower()
            if ext == ".csv":
                with open(path, newline="", encoding="utf-8-sig") as handle:
                    return [dict(row) for row in csv.DictReader(handle)]
            if ext == ".json":
                with open(path, encoding="utf-8-sig") as handle:
                    data = json.load(handle)
                if isinstance(data, dict):
                    data = next((data[k] for k in ("users", "books", "records", "data")
                                 if k in data and isinstance(data[k], list)), None)
                if not isinstance(data, list):
                    log_error("import", f"{path}: JSON must contain a list of records")
                    return None
                return [item for item in data if isinstance(item, dict)]
            log_error("import", f"unsupported file type: {path}")
            return None
        except FileNotFoundError:
            log_error("import", f"file not found: {path}")
            return None
        except PermissionError:
            log_error("import", f"permission denied: {path}")
            return None
        except (OSError, ValueError, csv.Error) as exc:
            log_error("import", f"{path}: {exc}")
            return None

    def import_users(self, path):
        """Import users from JSON or CSV. Returns (bool, message)."""
        records = self._read_records(clean_text(path))
        if records is None:
            return False, "Could not read the file. Check the path and format (JSON or CSV)."
        imported = skipped = 0
        for record in records:
            sid = _field(record, "StudentId")
            ok, _ = user_service.register_user(
                sid, _field(record, "Name"), _field(record, "Password"), _field(record, "tel") or None)
            if ok:
                imported += 1
                if _field(record, "IsAdmin").lower() in ("1", "true", "yes"):
                    user_service.set_privilege(sid, True)
            else:
                skipped += 1
        log_operation("IMPORT_USERS", "system", f"file={path} imported={imported} skipped={skipped}")
        return True, f"Import finished: {imported} imported, {skipped} skipped (invalid or duplicate)."

    def import_books(self, path):
        """Import books from JSON or CSV. Returns (bool, message)."""
        records = self._read_records(clean_text(path))
        if records is None:
            return False, "Could not read the file. Check the path and format (JSON or CSV)."
        imported = skipped = 0
        for record in records:
            ok, _ = book_service.add_book(
                _field(record, "BookName"),
                _field(record, "BookId"),
                _field(record, "Auth"),
                _field(record, "Category") or None,
                _field(record, "Publisher") or None,
                _field(record, "PublishTime") or None,
                _field(record, "NumStorage") or 0,
            )
            if ok:
                imported += 1
            else:
                skipped += 1
        log_operation("IMPORT_BOOKS", "system", f"file={path} imported={imported} skipped={skipped}")
        return True, f"Import finished: {imported} imported, {skipped} skipped (invalid or duplicate)."


data_service = DataService()
