"""Backup/restore, automatic backups and JSON/CSV import/export."""

import csv
import glob
import json
import os
import re
import sqlite3
import threading
import datetime

from config.settings import AUTO_BACKUP_INTERVAL_HOURS, FILE_PATHS
from services.auth_service import auth_service
from services.book_service import book_service
from services.user_service import user_service
from utils.database import DatabaseError, db_manager
from utils.logger import log_error, log_operation, log_system_event

SQLITE_HEADER = b"SQLite format 3\x00"
USER_EXPORT_FIELDS = ["StudentId", "Name", "IsAdmin", "tel", "CreateTime", "UpdateTime"]


def _normalize_record(record):
    """Normalise keys (case/underscore insensitive) and values to stripped strings."""
    result = {}
    for key, value in record.items():
        norm = re.sub(r"[^a-z]", "", str(key or "").lower())
        result[norm] = "" if value is None else str(value).strip()
    return result


def _pick(record, *names):
    for name in names:
        if record.get(name):
            return record[name]
    return ""


def _file_error(exc):
    if isinstance(exc, FileNotFoundError):
        return "File not found. Please check the path."
    if isinstance(exc, PermissionError):
        return "Permission denied when accessing the file."
    if isinstance(exc, json.JSONDecodeError):
        return "The JSON file is malformed."
    if isinstance(exc, UnicodeDecodeError):
        return "The file is not valid UTF-8 text."
    if isinstance(exc, csv.Error):
        return "The CSV file is malformed."
    return f"File operation failed: {exc}"


class DataService:
    """Handles backups, restores and data import/export."""

    def __init__(self):
        self._stop_event = threading.Event()
        self._thread = None

    @staticmethod
    def _actor():
        return auth_service.actor_id()

    @staticmethod
    def _copy_database(source_path, target_path):
        source = sqlite3.connect(source_path)
        target = None
        try:
            target = sqlite3.connect(target_path)
            source.backup(target)
        finally:
            if target is not None:
                target.close()
            source.close()

    def backup_database(self):
        """Create library_backup_<timestamp>.db in data/backup. Returns (bool, path or error)."""
        try:
            os.makedirs(FILE_PATHS["backup_dir"], exist_ok=True)
            stamp = datetime.datetime.now().strftime("%Y%m%d_%H%M%S_%f")
            path = os.path.join(FILE_PATHS["backup_dir"], f"library_backup_{stamp}.db")
            self._copy_database(db_manager.db_path, path)
        except (OSError, sqlite3.Error) as exc:
            log_error("backup_database", str(exc))
            return False, _file_error(exc) if isinstance(exc, OSError) else "Backup failed due to a database error."
        log_operation("backup", self._actor(), f"database backed up to {path}")
        return True, path

    def restore_database(self, backup_path):
        """Restore the database from a SQLite backup file. A safety backup is created first."""
        try:
            path = (backup_path or "").strip()
            if not path or not os.path.isfile(path):
                return False, "Backup file not found."
            with open(path, "rb") as handle:
                header = handle.read(16)
            if header != SQLITE_HEADER:
                return False, "The selected file is not a valid SQLite backup."
            self.backup_database()
            self._copy_database(path, db_manager.db_path)
        except (OSError, sqlite3.Error) as exc:
            log_error("restore_database", str(exc))
            return False, _file_error(exc) if isinstance(exc, OSError) else "Restore failed due to a database error."
        log_operation("restore", self._actor(), f"database restored from {path}")
        return True, "Database restored successfully from the selected backup."

    def list_backups(self):
        try:
            files = glob.glob(os.path.join(FILE_PATHS["backup_dir"], "library_backup_*.db"))
        except OSError:
            return []
        return sorted(files)

    def start_auto_backup(self, interval_hours=AUTO_BACKUP_INTERVAL_HOURS):
        """Start a daemon thread that backs up the database periodically."""
        if self._thread is not None and self._thread.is_alive():
            return self._thread
        interval = max(60.0, float(interval_hours) * 3600.0)
        self._stop_event.clear()

        def _loop():
            while not self._stop_event.wait(interval):
                ok, message = self.backup_database()
                log_system_event("auto_backup", message if ok else f"failed: {message}")

        self._thread = threading.Thread(target=_loop, name="auto-backup", daemon=True)
        self._thread.start()
        return self._thread

    def stop_auto_backup(self):
        self._stop_event.set()

    def _read_records(self, file_path):
        ext = os.path.splitext(file_path)[1].lower()
        if ext not in (".json", ".csv"):
            raise ValueError("Unsupported file type. Use .json or .csv.")
        with open(file_path, "r", encoding="utf-8-sig", newline="") as handle:
            if ext == ".json":
                data = json.load(handle)
                if isinstance(data, dict):
                    for key in ("users", "books", "records", "data"):
                        if isinstance(data.get(key), list):
                            data = data[key]
                            break
                if not isinstance(data, list):
                    raise ValueError("JSON file must contain a list of records.")
                return [item for item in data if isinstance(item, dict)]
            return [dict(row) for row in csv.DictReader(handle)]

    def export_users_csv(self, file_path):
        """Export user data (without password hashes) to CSV."""
        try:
            users = user_service.get_all_users()
            with open(file_path, "w", newline="", encoding="utf-8") as handle:
                writer = csv.DictWriter(handle, fieldnames=USER_EXPORT_FIELDS, extrasaction="ignore")
                writer.writeheader()
                writer.writerows(users)
        except DatabaseError as exc:
            return False, str(exc)
        except OSError as exc:
            log_error("export_users_csv", str(exc))
            return False, _file_error(exc)
        log_operation("export_users", self._actor(), f"{len(users)} users exported to {file_path}")
        return True, f"Exported {len(users)} user(s) to {file_path} (password hashes are not exported)."

    def export_books_json(self, file_path):
        """Export book data to JSON."""
        try:
            books = book_service.get_all_books()
            with open(file_path, "w", encoding="utf-8") as handle:
                json.dump(books, handle, ensure_ascii=False, indent=2)
        except DatabaseError as exc:
            return False, str(exc)
        except OSError as exc:
            log_error("export_books_json", str(exc))
            return False, _file_error(exc)
        log_operation("export_books", self._actor(), f"{len(books)} book records exported to {file_path}")
        return True, f"Exported {len(books)} book record(s) to {file_path}."

    def import_users(self, file_path):
        """Import users from a JSON or CSV file. Passwords are required per record."""
        try:
            records = self._read_records(file_path)
        except (OSError, ValueError, UnicodeDecodeError, csv.Error) as exc:
            return False, _file_error(exc) if not isinstance(exc, ValueError) or isinstance(exc, json.JSONDecodeError) else str(exc)
        added = skipped = 0
        issues = []
        for index, raw in enumerate(records, start=1):
            rec = _normalize_record(raw)
            sid = _pick(rec, "studentid")
            try:
                ok, msg = user_service.register_user(
                    sid, _pick(rec, "name"), _pick(rec, "password"), _pick(rec, "tel", "contact", "phone") or None
                )
            except DatabaseError as exc:
                ok, msg = False, str(exc)
            if ok:
                added += 1
                if _pick(rec, "isadmin").lower() in ("1", "true", "yes"):
                    user_service.set_admin_flag(sid, True)
            else:
                skipped += 1
                issues.append(f"record {index}: {msg}")
        log_operation("import_users", self._actor(), f"file={file_path} added={added} skipped={skipped}")
        summary = f"Imported {added} user(s); skipped {skipped}."
        if issues:
            summary += " Examples: " + "; ".join(issues[:3])
        return True, summary

    def import_books(self, file_path):
        """Import books from a JSON or CSV file."""
        try:
            records = self._read_records(file_path)
        except (OSError, ValueError, UnicodeDecodeError, csv.Error) as exc:
            return False, _file_error(exc) if not isinstance(exc, ValueError) or isinstance(exc, json.JSONDecodeError) else str(exc)
        added = skipped = 0
        issues = []
        for index, raw in enumerate(records, start=1):
            rec = _normalize_record(raw)
            try:
                ok, msg = book_service.add_book(
                    _pick(rec, "bookname", "title"),
                    _pick(rec, "bookid", "isbn", "id"),
                    _pick(rec, "auth", "author"),
                    _pick(rec, "category") or None,
                    _pick(rec, "publisher") or None,
                    _pick(rec, "publishtime", "publishdate") or None,
                    _pick(rec, "numstorage", "stock", "quantity") or "0",
                )
            except DatabaseError as exc:
                ok, msg = False, str(exc)
            if ok:
                added += 1
            else:
                skipped += 1
                issues.append(f"record {index}: {msg}")
        log_operation("import_books", self._actor(), f"file={file_path} added={added} skipped={skipped}")
        summary = f"Imported {added} book(s); skipped {skipped}."
        if issues:
            summary += " Examples: " + "; ".join(issues[:3])
        return True, summary


data_service = DataService()
