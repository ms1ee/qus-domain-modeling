"""Backup and recovery, plus JSON/CSV import and export of users and books."""
import csv
import json
import os
import sqlite3
import threading
from datetime import datetime

from config.settings import BACKUP_INTERVAL_HOURS, BACKUP_KEEP_COUNT, FILE_PATHS
from services.auth_service import auth_service
from services.book_service import book_service
from services.user_service import user_service
from utils.database import db_manager
from utils.logger import log_error, log_operation

BACKUP_PREFIX = "library_backup_"
USER_EXPORT_FIELDS = ["StudentId", "Name", "IsAdmin", "tel", "CreateTime", "UpdateTime"]
BOOK_EXPORT_FIELDS = [
    "BookName", "BookId", "Auth", "Category", "Publisher", "PublishTime",
    "NumStorage", "NumCanBorrow", "NumBookinged",
]
USER_ALIASES = {
    "studentid": "student_id", "student_id": "student_id", "id": "student_id",
    "name": "name", "password": "password", "pwd": "password",
    "tel": "tel", "phone": "tel", "contact": "tel",
}
BOOK_ALIASES = {
    "bookname": "book_name", "book_name": "book_name", "title": "book_name",
    "bookid": "book_id", "book_id": "book_id", "id": "book_id",
    "auth": "auth", "author": "auth",
    "category": "category", "publisher": "publisher",
    "publishtime": "publish_time", "publish_time": "publish_time",
    "numstorage": "num_storage", "num_storage": "num_storage",
    "stock": "num_storage", "quantity": "num_storage",
}


def _actor():
    user = auth_service.current_user
    return user["StudentId"] if user else "system"


def _normalize(record, aliases):
    """Map file column names (any case / alias) to canonical field names."""
    result = {}
    for key, value in record.items():
        if key is None:
            continue
        canonical = aliases.get(str(key).strip().lower().replace(" ", "_"))
        if canonical and canonical not in result:
            result[canonical] = "" if value is None else str(value).strip()
    return result


def _export_path(kind, extension):
    stamp = datetime.now().strftime("%Y%m%d_%H%M%S")
    return os.path.join(FILE_PATHS["export_dir"], f"{kind}_{stamp}.{extension}")


class BackupService:
    """Creates and restores database backups and handles data import/export."""

    def __init__(self):
        self._stop_event = threading.Event()
        self._thread = None

    # ----- backups ---------------------------------------------------------
    def backup_database(self):
        """Copy the database to data/backup. Returns the file path or None."""
        try:
            os.makedirs(FILE_PATHS["backup_dir"], exist_ok=True)
            stamp = datetime.now().strftime("%Y%m%d_%H%M%S")
            target = os.path.join(FILE_PATHS["backup_dir"], f"{BACKUP_PREFIX}{stamp}.db")
            source = sqlite3.connect(db_manager.db_path, timeout=10)
            destination = sqlite3.connect(target)
            try:
                source.backup(destination)
            finally:
                destination.close()
                source.close()
        except (OSError, sqlite3.Error) as exc:
            log_error("BACKUP", str(exc))
            return None
        self.cleanup_old_backups()
        log_operation("BACKUP", _actor(), target)
        return target

    def list_backups(self):
        """Backup files, newest first."""
        try:
            names = [n for n in os.listdir(FILE_PATHS["backup_dir"])
                     if n.startswith(BACKUP_PREFIX) and n.endswith(".db")]
        except OSError:
            return []
        return sorted((os.path.join(FILE_PATHS["backup_dir"], n) for n in names), reverse=True)

    def cleanup_old_backups(self, keep=BACKUP_KEEP_COUNT):
        for old in self.list_backups()[keep:]:
            try:
                os.remove(old)
            except OSError as exc:
                log_error("BACKUP_CLEANUP", str(exc))

    def restore_backup(self, backup_path):
        """Replace the database with a backup. Returns True/False."""
        if not backup_path or not os.path.isfile(backup_path):
            log_error("RESTORE", f"backup file not found: {backup_path}")
            return False
        if self.backup_database() is None:
            log_error("RESTORE", "safety backup failed; restore aborted")
            return False
        source = None
        target = None
        try:
            db_manager.close_all()
            source = sqlite3.connect(backup_path)
            source.execute("SELECT COUNT(*) FROM sqlite_master").fetchone()
            target = sqlite3.connect(db_manager.db_path)
            source.backup(target)
        except (OSError, sqlite3.Error) as exc:
            log_error("RESTORE", str(exc))
            return False
        finally:
            for conn in (source, target):
                if conn is not None:
                    conn.close()
        db_manager.create_schema()
        log_operation("RESTORE", _actor(), backup_path)
        return True

    def start_periodic_backup(self, interval_hours=BACKUP_INTERVAL_HOURS):
        """Start a daemon thread that backs up the database periodically."""
        if self._thread is not None and self._thread.is_alive():
            return False
        self._stop_event.clear()
        interval = max(float(interval_hours), 0.001) * 3600

        def worker():
            while not self._stop_event.wait(interval):
                self.backup_database()

        self._thread = threading.Thread(target=worker, name="periodic-backup", daemon=True)
        self._thread.start()
        return True

    def stop_periodic_backup(self):
        self._stop_event.set()

    # ----- export ----------------------------------------------------------
    def export_users_csv(self, path=None):
        """Export users (without passwords) to CSV. Returns the path or None."""
        rows = user_service.get_all_users()
        target = path or _export_path("users", "csv")
        try:
            os.makedirs(os.path.dirname(os.path.abspath(target)), exist_ok=True)
            with open(target, "w", newline="", encoding="utf-8-sig") as handle:
                writer = csv.DictWriter(handle, fieldnames=USER_EXPORT_FIELDS, extrasaction="ignore")
                writer.writeheader()
                writer.writerows(rows)
        except OSError as exc:
            log_error("EXPORT_USERS", str(exc))
            return None
        log_operation("EXPORT_USERS", _actor(), f"{len(rows)} rows -> {target}")
        return target

    def export_books_json(self, path=None):
        """Export all books to JSON. Returns the path or None."""
        rows = book_service.get_all_books()
        target = path or _export_path("books", "json")
        try:
            os.makedirs(os.path.dirname(os.path.abspath(target)), exist_ok=True)
            with open(target, "w", encoding="utf-8") as handle:
                json.dump([{k: r.get(k) for k in BOOK_EXPORT_FIELDS} for r in rows],
                          handle, indent=2, ensure_ascii=False, default=str)
        except OSError as exc:
            log_error("EXPORT_BOOKS", str(exc))
            return None
        log_operation("EXPORT_BOOKS", _actor(), f"{len(rows)} rows -> {target}")
        return target

    # ----- import ----------------------------------------------------------
    @staticmethod
    def _load_records(path, root_key):
        """Read records from a .json or .csv file. Returns a list of dicts or None."""
        try:
            extension = os.path.splitext(path)[1].lower()
            if extension == ".json":
                with open(path, "r", encoding="utf-8-sig") as handle:
                    data = json.load(handle)
                if isinstance(data, dict):
                    data = data.get(root_key, [])
                if not isinstance(data, list):
                    raise ValueError("JSON must contain a list of records.")
                return [r for r in data if isinstance(r, dict)]
            if extension == ".csv":
                with open(path, "r", newline="", encoding="utf-8-sig") as handle:
                    return [dict(r) for r in csv.DictReader(handle)]
            log_error("IMPORT", f"unsupported file type: {path}")
            return None
        except (FileNotFoundError, PermissionError) as exc:
            log_error("IMPORT", f"cannot open {path}: {exc}")
            return None
        except (OSError, ValueError, UnicodeDecodeError, csv.Error) as exc:
            log_error("IMPORT", f"cannot parse {path}: {exc}")
            return None

    def import_users(self, path):
        """Import users from JSON/CSV. Returns (added_count, errors) or None on file errors."""
        records = self._load_records(path, "users")
        if records is None:
            return None
        added = 0
        errors = []
        for index, raw in enumerate(records, start=1):
            rec = _normalize(raw, USER_ALIASES)
            ok, msg = user_service.register_user(
                rec.get("student_id", ""), rec.get("name", ""), rec.get("password", ""), rec.get("tel") or None
            )
            if ok:
                added += 1
            else:
                errors.append(f"Record {index}: {msg}")
        log_operation("IMPORT_USERS", _actor(), f"added={added} errors={len(errors)}")
        return added, errors

    def import_books(self, path):
        """Import books from JSON/CSV. Returns (added_count, errors) or None on file errors."""
        records = self._load_records(path, "books")
        if records is None:
            return None
        added = 0
        errors = []
        for index, raw in enumerate(records, start=1):
            rec = _normalize(raw, BOOK_ALIASES)
            ok, msg = book_service.add_book(
                rec.get("book_name", ""),
                rec.get("book_id", ""),
                rec.get("auth", ""),
                rec.get("category") or None,
                rec.get("publisher") or None,
                rec.get("publish_time") or None,
                rec.get("num_storage") or "0",
            )
            if ok:
                added += 1
            else:
                errors.append(f"Record {index}: {msg}")
        log_operation("IMPORT_BOOKS", _actor(), f"added={added} errors={len(errors)}")
        return added, errors


backup_service = BackupService()
