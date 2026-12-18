"""Data import/export, database backup and recovery, and periodic backup scheduling."""
import csv
import glob
import json
import os
import sqlite3
import threading
import time
from datetime import datetime

from config.settings import BACKUP_INTERVAL_SECONDS, FILE_PATHS
from services.auth_service import auth_service
from services.book_service import book_service
from services.user_service import user_service
from utils.database import REQUIRED_TABLES, DatabaseError, db_manager
from utils.logger import log_error, log_operation, log_system_event

USER_EXPORT_FIELDS = ["StudentId", "Name", "IsAdmin", "tel", "CreateTime"]
BOOK_EXPORT_FIELDS = ["BookName", "BookId", "Auth", "Category", "Publisher", "PublishTime", "NumStorage"]

BOOK_FIELD_ALIASES = {
    "BookName": ["book_name", "title", "name"],
    "BookId": ["book_id", "id", "isbn"],
    "Auth": ["author", "auth"],
    "Category": ["category"],
    "Publisher": ["publisher"],
    "PublishTime": ["publish_time", "publication_time", "date"],
    "NumStorage": ["num_storage", "stock", "stock_quantity", "quantity"],
}

USER_FIELD_ALIASES = {
    "StudentId": ["student_id", "id"],
    "Name": ["name"],
    "Password": ["password"],
    "tel": ["contact", "phone"],
    "IsAdmin": ["is_admin", "admin"],
}


def _clean(value):
    return "" if value is None else str(value).strip()


def _normalize(record, aliases):
    lowered = {str(key).strip().lower(): value for key, value in record.items() if key is not None}
    result = {}
    for canonical, names in aliases.items():
        for name in [canonical.lower()] + names:
            if name in lowered:
                result[canonical] = lowered[name]
                break
    return result


def _to_bool(value):
    if isinstance(value, bool):
        return value
    if value is None:
        return False
    return str(value).strip().lower() in ("1", "true", "yes", "y", "admin")


def _operator():
    user = auth_service.current_user
    return user["StudentId"] if user else "system"


class DataService:
    # ----- export ----------------------------------------------------------
    def _export_path(self, prefix, extension):
        os.makedirs(FILE_PATHS["export_dir"], exist_ok=True)
        stamp = datetime.now().strftime("%Y%m%d_%H%M%S")
        return os.path.join(FILE_PATHS["export_dir"], f"{prefix}_{stamp}.{extension}")

    def export_users_csv(self, path=None):
        """Export user accounts (without password hashes) as CSV. Returns the file path or None."""
        try:
            target = path or self._export_path("users", "csv")
            with open(target, "w", newline="", encoding="utf-8-sig") as handle:
                writer = csv.DictWriter(handle, fieldnames=USER_EXPORT_FIELDS, extrasaction="ignore")
                writer.writeheader()
                for user in user_service.get_all_users():
                    row = dict(user)
                    row["IsAdmin"] = int(row.get("IsAdmin") or 0)
                    writer.writerow(row)
        except (OSError, csv.Error) as exc:
            log_error("export_users_csv", str(exc))
            return None
        log_operation("export_users", _operator(), f"exported users to {target}")
        return target

    @staticmethod
    def _book_record(book):
        record = {field: book.get(field) for field in BOOK_EXPORT_FIELDS}
        record["NumStorage"] = int(book.get("NumStorage") or 0)
        return record

    def export_books_json(self, path=None):
        """Export book data as JSON. Returns the file path or None."""
        try:
            target = path or self._export_path("books", "json")
            records = [self._book_record(book) for book in book_service.get_all_books()]
            with open(target, "w", encoding="utf-8") as handle:
                json.dump(records, handle, ensure_ascii=False, indent=2)
        except (OSError, TypeError, ValueError) as exc:
            log_error("export_books_json", str(exc))
            return None
        log_operation("export_books", _operator(), f"exported books to {target}")
        return target

    def export_books_csv(self, path=None):
        """Export book data as CSV. Returns the file path or None."""
        try:
            target = path or self._export_path("books", "csv")
            with open(target, "w", newline="", encoding="utf-8-sig") as handle:
                writer = csv.DictWriter(handle, fieldnames=BOOK_EXPORT_FIELDS, extrasaction="ignore")
                writer.writeheader()
                for book in book_service.get_all_books():
                    writer.writerow(self._book_record(book))
        except (OSError, csv.Error) as exc:
            log_error("export_books_csv", str(exc))
            return None
        log_operation("export_books", _operator(), f"exported books to {target}")
        return target

    # ----- import ----------------------------------------------------------
    @staticmethod
    def _read_records(path):
        """Read records from a JSON or CSV file. Returns a list, or None on failure."""
        target = _clean(path)
        extension = os.path.splitext(target)[1].lower()
        try:
            if extension == ".json":
                with open(target, "r", encoding="utf-8") as handle:
                    data = json.load(handle)
                if isinstance(data, dict):
                    for key in ("records", "users", "books", "data"):
                        if isinstance(data.get(key), list):
                            data = data[key]
                            break
                    else:
                        data = [data]
                if not isinstance(data, list):
                    raise ValueError("JSON root must be a list of records.")
                return data
            if extension == ".csv":
                with open(target, "r", newline="", encoding="utf-8-sig") as handle:
                    return list(csv.DictReader(handle))
            log_error("import_file", f"unsupported file type: {target}")
            return None
        except (OSError, ValueError, UnicodeDecodeError, csv.Error) as exc:
            log_error("import_file", f"{target}: {exc}")
            return None

    @staticmethod
    def _summary(kind, created, failed):
        message = f"Imported {created} {kind}. Failed: {len(failed)}."
        if failed:
            message += " Details: " + "; ".join(failed[:5])
            if len(failed) > 5:
                message += " ..."
        return message

    def import_users(self, path):
        """Import user accounts from JSON or CSV. Passwords in the file are hashed on import."""
        records = self._read_records(path)
        if records is None:
            return False, "Could not read the file. Check the path and the format (JSON or CSV)."
        if not records:
            return False, "The file contains no records."
        created, failed = 0, []
        for index, raw in enumerate(records, start=1):
            if not isinstance(raw, dict):
                failed.append(f"record {index}: invalid format")
                continue
            data = _normalize(raw, USER_FIELD_ALIASES)
            ok, message = user_service.add_user(
                _clean(data.get("StudentId")),
                _clean(data.get("Name")),
                _clean(data.get("Password")),
                _clean(data.get("tel")) or None,
                _to_bool(data.get("IsAdmin")),
                operator=_operator(),
            )
            if ok:
                created += 1
            else:
                failed.append(f"record {index}: {message}")
        return True, self._summary("user(s)", created, failed)

    def import_books(self, path):
        """Import books from JSON or CSV. Duplicate or invalid records are reported and skipped."""
        records = self._read_records(path)
        if records is None:
            return False, "Could not read the file. Check the path and the format (JSON or CSV)."
        if not records:
            return False, "The file contains no records."
        created, failed = 0, []
        for index, raw in enumerate(records, start=1):
            if not isinstance(raw, dict):
                failed.append(f"record {index}: invalid format")
                continue
            data = _normalize(raw, BOOK_FIELD_ALIASES)
            raw_stock = _clean(data.get("NumStorage")) or "0"
            try:
                stock = int(raw_stock)
            except ValueError:
                failed.append(f"record {index}: stock quantity is not an integer")
                continue
            ok, message = book_service.add_book(
                _clean(data.get("BookName")),
                _clean(data.get("BookId")),
                _clean(data.get("Auth")),
                _clean(data.get("Category")) or None,
                _clean(data.get("Publisher")) or None,
                _clean(data.get("PublishTime")) or None,
                stock,
            )
            if ok:
                created += 1
            else:
                failed.append(f"record {index}: {message}")
        return True, self._summary("book(s)", created, failed)

    # ----- backup and recovery --------------------------------------------
    def backup_database(self):
        """Create a timestamped backup in data/backup. Returns the backup path or None."""
        try:
            os.makedirs(FILE_PATHS["backup_dir"], exist_ok=True)
            target = os.path.join(
                FILE_PATHS["backup_dir"],
                f"library_backup_{datetime.now():%Y%m%d_%H%M%S_%f}.db",
            )
            db_manager.backup_to(target)
        except (OSError, sqlite3.Error, DatabaseError) as exc:
            log_error("backup_database", str(exc))
            return None
        log_system_event("backup", f"created {target}")
        return target

    def list_backups(self):
        folder = FILE_PATHS["backup_dir"]
        try:
            names = os.listdir(folder)
        except OSError:
            return []
        return sorted(
            os.path.join(folder, name)
            for name in names
            if name.startswith("library_backup_") and name.endswith(".db")
        )

    @staticmethod
    def _looks_like_library_db(path):
        try:
            conn = sqlite3.connect(path)
            try:
                tables = {row[0] for row in conn.execute("SELECT name FROM sqlite_master WHERE type='table'")}
            finally:
                conn.close()
            return set(REQUIRED_TABLES).issubset(tables)
        except sqlite3.Error:
            return False

    def restore_database(self, backup_path):
        """Restore the database from a backup file after taking a safety backup."""
        path = _clean(backup_path)
        if not path or not os.path.isfile(path):
            return False, "Backup file not found."
        if not self._looks_like_library_db(path):
            return False, "The selected file is not a valid library database backup."
        safety = self.backup_database()
        try:
            db_manager.restore_from(path)
        except (OSError, sqlite3.Error) as exc:
            log_error("restore_database", str(exc))
            return False, "Restore failed because of a file or database error."
        log_operation("restore", _operator(), f"restored database from {path}")
        note = f" Safety copy saved at {safety}." if safety else " (Safety copy could not be created.)"
        return True, f"Database restored from {path}.{note}"

    # ----- periodic backup helper -----------------------------------------
    def latest_backup_age(self):
        backups = self.list_backups()
        if not backups:
            return None
        try:
            return time.time() - max(os.path.getmtime(path) for path in backups)
        except OSError:
            return None


class PeriodicBackupScheduler:
    def __init__(self, interval_seconds=BACKUP_INTERVAL_SECONDS):
        self.interval_seconds = interval_seconds
        self._stop_event = threading.Event()
        self._thread = None

    def start(self):
        if self._thread and self._thread.is_alive():
            return
        self._stop_event.clear()
        self._thread = threading.Thread(target=self._run, name="periodic-backup", daemon=True)
        self._thread.start()

    def _needs_backup(self):
        age = data_service.latest_backup_age()
        return age is None or age >= self.interval_seconds

    def _do_backup(self):
        try:
            data_service.backup_database()
        except Exception as exc:
            log_error("periodic_backup", str(exc))

    def _run(self):
        if self._needs_backup():
            self._do_backup()
        while not self._stop_event.wait(self.interval_seconds):
            self._do_backup()

    def stop(self):
        self._stop_event.set()


data_service = DataService()
periodic_backup_scheduler = PeriodicBackupScheduler()
