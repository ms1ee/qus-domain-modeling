"""Backup/restore, periodic backups and JSON/CSV import and export."""
import csv
import json
import os
import re
import sqlite3
import threading
from datetime import datetime

from config.settings import BACKUP_INTERVAL_SECONDS, FILE_PATHS
from services.book_service import book_service
from services.user_service import user_service
from utils.database import DatabaseError, db_manager
from utils.logger import log_error, log_operation, log_system_event

USER_EXPORT_FIELDS = ["student_id", "name", "is_admin", "tel", "create_time"]
BOOK_EXPORT_FIELDS = ["book_id", "book_name", "auth", "category", "publisher",
                      "publish_time", "num_storage", "num_can_borrow", "num_booking"]

KEY_ALIASES = {
    "studentid": "student_id",
    "name": "name",
    "password": "password",
    "tel": "tel",
    "contact": "tel",
    "isadmin": "is_admin",
    "bookid": "book_id",
    "bookname": "book_name",
    "title": "book_name",
    "auth": "auth",
    "author": "auth",
    "category": "category",
    "publisher": "publisher",
    "publishtime": "publish_time",
    "numstorage": "num_storage",
    "stock": "num_storage",
}


def _stamp():
    return datetime.now().strftime("%Y%m%d_%H%M%S")


def _normalize_key(key):
    return re.sub(r"[^a-z0-9]", "", str(key).lower())


def _map_record(raw):
    mapped = {}
    for key, value in raw.items():
        if value is None:
            continue
        alias = KEY_ALIASES.get(_normalize_key(key))
        if alias:
            mapped[alias] = value.strip() if isinstance(value, str) else value
    return mapped


def _truthy(value):
    if isinstance(value, bool):
        return value
    if isinstance(value, (int, float)):
        return value == 1
    return str(value).strip().lower() in ("1", "true", "yes", "y", "admin")


def _copy_database(source_path, target_path):
    """Copy a whole SQLite database using the online backup API."""
    src = sqlite3.connect(source_path, timeout=10)
    try:
        dst = sqlite3.connect(target_path, timeout=10)
        try:
            src.backup(dst)
        finally:
            dst.close()
    finally:
        src.close()


class DataService:
    def __init__(self):
        self._stop_event = threading.Event()
        self._backup_thread = None

    # ----- backup and recovery --------------------------------------------
    def backup_database(self):
        """Create library_backup_*.db in data/backup. Returns the path or None."""
        try:
            os.makedirs(FILE_PATHS["backup_dir"], exist_ok=True)
            target = os.path.join(FILE_PATHS["backup_dir"], f"library_backup_{_stamp()}.db")
            _copy_database(db_manager.db_path, target)
        except (OSError, sqlite3.Error) as exc:
            log_error("backup", str(exc))
            return None
        log_system_event("backup", target)
        return target

    def list_backups(self):
        folder = FILE_PATHS["backup_dir"]
        try:
            if not os.path.isdir(folder):
                return []
            names = [n for n in os.listdir(folder)
                     if n.startswith("library_backup_") and n.endswith((".db", ".sql"))]
        except OSError as exc:
            log_error("list_backups", str(exc))
            return []
        return sorted(os.path.join(folder, n) for n in names)

    def restore_database(self, backup_path):
        """Restore the database from a backup file. Returns True on success."""
        if not backup_path or not os.path.isfile(backup_path):
            log_error("restore", f"backup not found: {backup_path}")
            return False
        try:
            check = sqlite3.connect(backup_path, timeout=10)
            try:
                tables = check.execute(
                    "SELECT name FROM sqlite_master WHERE type='table' AND name='user'"
                ).fetchall()
            finally:
                check.close()
            if not tables:
                log_error("restore", f"not a library backup: {backup_path}")
                return False
            self.backup_database()  # safety snapshot of the current data
            db_manager.close_all()
            _copy_database(backup_path, db_manager.db_path)
            db_manager.create_tables()
        except (OSError, sqlite3.Error, DatabaseError) as exc:
            log_error("restore", str(exc))
            return False
        log_system_event("restore", f"from={backup_path}")
        return True

    def start_periodic_backup(self, interval_seconds=BACKUP_INTERVAL_SECONDS):
        """Start a background thread that backs up the database periodically."""
        if self._backup_thread is not None and self._backup_thread.is_alive():
            return False
        self._stop_event.clear()

        def loop():
            while not self._stop_event.wait(interval_seconds):
                self.backup_database()

        self._backup_thread = threading.Thread(target=loop, name="periodic-backup", daemon=True)
        self._backup_thread.start()
        log_system_event("periodic_backup", f"interval={interval_seconds}s")
        return True

    def stop_periodic_backup(self):
        self._stop_event.set()

    # ----- export ----------------------------------------------------------
    def export_users_csv(self, path=None):
        """Export user data as CSV (passwords are never exported). Returns the path or None."""
        users = user_service.get_all_users()
        target = path or os.path.join(FILE_PATHS["export_dir"], f"users_{_stamp()}.csv")
        try:
            os.makedirs(os.path.dirname(os.path.abspath(target)), exist_ok=True)
            with open(target, "w", newline="", encoding="utf-8-sig") as fh:
                writer = csv.writer(fh)
                writer.writerow(USER_EXPORT_FIELDS)
                for user in users:
                    writer.writerow([user.student_id, user.name, user.is_admin,
                                     user.tel or "", user.create_time or ""])
        except (OSError, csv.Error) as exc:
            log_error("export_users", str(exc))
            return None
        log_operation("export_users", "admin", target)
        return target

    def export_books_json(self, path=None):
        """Export book data as JSON. Returns the path or None."""
        books = book_service.get_all_books()
        target = path or os.path.join(FILE_PATHS["export_dir"], f"books_{_stamp()}.json")
        data = [{field: getattr(book, field) for field in BOOK_EXPORT_FIELDS} for book in books]
        try:
            os.makedirs(os.path.dirname(os.path.abspath(target)), exist_ok=True)
            with open(target, "w", encoding="utf-8") as fh:
                json.dump(data, fh, ensure_ascii=False, indent=2)
        except (OSError, TypeError, ValueError) as exc:
            log_error("export_books", str(exc))
            return None
        log_operation("export_books", "admin", target)
        return target

    # ----- import ----------------------------------------------------------
    def _read_json(self, path):
        with open(path, "r", encoding="utf-8") as fh:
            data = json.load(fh)
        if isinstance(data, list):
            return data
        if isinstance(data, dict):
            records = []
            for key in ("users", "books", "records"):
                value = data.get(key)
                if isinstance(value, list):
                    records.extend(value)
            return records if records else [data]
        raise ValueError("unsupported JSON structure")

    def _read_csv(self, path):
        with open(path, "r", encoding="utf-8-sig", newline="") as fh:
            return list(csv.DictReader(fh))

    def import_file(self, path):
        """Import users and/or books from a JSON or CSV file. Returns (success, message)."""
        path = (path or "").strip().strip('"').strip("'")
        if not path:
            return False, "No file path was provided."
        if not os.path.isfile(path):
            return False, f"File not found: {path}"
        ext = os.path.splitext(path)[1].lower()
        try:
            if ext == ".json":
                raw_records = self._read_json(path)
            elif ext == ".csv":
                raw_records = self._read_csv(path)
            else:
                return False, "Unsupported file type. Please use a .json or .csv file."
        except FileNotFoundError:
            return False, "File not found."
        except PermissionError:
            return False, "Permission denied while reading the file."
        except (OSError, ValueError, csv.Error) as exc:
            log_error("import", str(exc))
            return False, f"Could not parse the file: {exc}"

        imported = skipped = 0
        issues = []
        for raw in raw_records:
            if not isinstance(raw, dict):
                skipped += 1
                issues.append("record is not an object")
                continue
            mapped = _map_record(raw)
            if "student_id" in mapped:
                ok, msg = user_service.create_user(
                    mapped.get("student_id"),
                    mapped.get("name"),
                    mapped.get("password"),
                    mapped.get("tel"),
                    is_admin=_truthy(mapped.get("is_admin", 0)),
                    operator="import",
                )
            elif "book_id" in mapped:
                ok, msg = book_service.add_book(
                    book_name=mapped.get("book_name"),
                    book_id=mapped.get("book_id"),
                    auth=mapped.get("auth"),
                    category=mapped.get("category"),
                    publisher=mapped.get("publisher"),
                    publish_time=mapped.get("publish_time"),
                    num_storage=mapped.get("num_storage", 0),
                )
            else:
                ok, msg = False, "record has neither a student ID nor a book ID"
            if ok:
                imported += 1
            else:
                skipped += 1
                if len(issues) < 5:
                    issues.append(msg)

        summary = f"Import finished: {imported} imported, {skipped} skipped."
        if issues:
            summary += "\n  Sample issues: " + "; ".join(issues)
        log_operation("import", "admin", f"file={path}, imported={imported}, skipped={skipped}")
        return True, summary


data_service = DataService()
