"""Data import/export, database backup and recovery, and automatic backups."""
import csv
import json
import os
import re
import sqlite3
import threading
from datetime import datetime

from config.settings import AUTO_BACKUP_INTERVAL_HOURS, BACKUP_DIR, EXPORT_DIR
from services.auth_service import auth_service
from services.book_service import book_service
from services.user_service import user_service
from utils.database import DatabaseError, db_manager
from utils.logger import log_error, log_operation, log_system_event

USER_EXPORT_FIELDS = ["StudentId", "Name", "IsAdmin", "tel", "CreateTime", "UpdateTime"]
BOOK_EXPORT_FIELDS = ["BookName", "BookId", "Auth", "Category", "Publisher", "PublishTime", "NumStorage"]

USER_ALIASES = {
    "studentid": "student_id", "name": "name", "password": "password", "tel": "tel",
    "contact": "tel", "phone": "tel", "isadmin": "is_admin",
}
BOOK_ALIASES = {
    "bookname": "book_name", "title": "book_name", "bookid": "book_id", "auth": "auth",
    "author": "auth", "category": "category", "publisher": "publisher",
    "publishtime": "publish_time", "numstorage": "num_storage", "stock": "num_storage",
}


def _actor() -> str:
    user = auth_service.current_user
    return user.student_id if user else "system"


def _error_text(exc: Exception, path: str) -> str:
    if isinstance(exc, FileNotFoundError):
        return f"File not found: {path}"
    if isinstance(exc, PermissionError):
        return f"Permission denied for file: {path}"
    if isinstance(exc, (ValueError, json.JSONDecodeError)):
        return f"Invalid file content: {exc}"
    if isinstance(exc, OSError):
        return f"File operation failed: {exc.strerror or exc}"
    return f"Operation failed: {exc}"


def _resolve_path(path, default_name: str, default_ext: str) -> str:
    if not path or not str(path).strip():
        path = os.path.join(EXPORT_DIR, default_name + default_ext)
    path = str(path).strip()
    if not os.path.splitext(path)[1]:
        path += default_ext
    return path


def _normalize_key(key) -> str:
    return re.sub(r"[\s_\-]", "", str(key)).lower()


def _map_record(record, aliases):
    if not isinstance(record, dict):
        return None
    mapped = {}
    for key, value in record.items():
        target = aliases.get(_normalize_key(key))
        if target:
            mapped[target] = "" if value is None else str(value).strip()
    return mapped


def _read_records(path, aliases) -> list:
    ext = os.path.splitext(path)[1].lower()
    if ext == ".json":
        with open(path, "r", encoding="utf-8") as fh:
            data = json.load(fh)
        if isinstance(data, dict):
            for value in data.values():
                if isinstance(value, list):
                    data = value
                    break
        if not isinstance(data, list):
            raise ValueError("JSON file must contain a list of records.")
        return [_map_record(r, aliases) for r in data]
    if ext == ".csv":
        with open(path, "r", newline="", encoding="utf-8-sig") as fh:
            return [_map_record(r, aliases) for r in csv.DictReader(fh)]
    raise ValueError("Unsupported file format. Use .json or .csv.")


def _write_records(path, records, fieldnames) -> None:
    ext = os.path.splitext(path)[1].lower()
    os.makedirs(os.path.dirname(os.path.abspath(path)), exist_ok=True)
    if ext == ".json":
        with open(path, "w", encoding="utf-8") as fh:
            json.dump(records, fh, ensure_ascii=False, indent=2)
    elif ext == ".csv":
        with open(path, "w", newline="", encoding="utf-8-sig") as fh:
            writer = csv.DictWriter(fh, fieldnames=fieldnames)
            writer.writeheader()
            writer.writerows(records)
    else:
        raise ValueError("Unsupported file format. Use .json or .csv.")


class DataService:
    # ---------------- Export ----------------
    def export_users(self, path=None):
        """Export user data (never includes passwords). Default format: CSV."""
        try:
            target = _resolve_path(path, "users_export", ".csv")
            rows = db_manager.execute_query(
                "SELECT StudentId, Name, IsAdmin, tel, CreateTime, UpdateTime FROM user ORDER BY StudentId"
            )
            _write_records(target, rows, USER_EXPORT_FIELDS)
        except (OSError, ValueError, DatabaseError) as exc:
            log_error("EXPORT_USERS", str(exc))
            return False, _error_text(exc, str(path))
        log_operation("EXPORT_USERS", _actor(), f"exported {len(rows)} users to {target}")
        return True, f"Exported {len(rows)} user(s) to {target}."

    def export_books(self, path=None):
        """Export book data. Default format: JSON."""
        try:
            target = _resolve_path(path, "books_export", ".json")
            rows = db_manager.execute_query(
                "SELECT BookName, BookId, Auth, Category, Publisher, PublishTime, NumStorage FROM book ORDER BY BookId"
            )
            _write_records(target, rows, BOOK_EXPORT_FIELDS)
        except (OSError, ValueError, DatabaseError) as exc:
            log_error("EXPORT_BOOKS", str(exc))
            return False, _error_text(exc, str(path))
        log_operation("EXPORT_BOOKS", _actor(), f"exported {len(rows)} books to {target}")
        return True, f"Exported {len(rows)} book(s) to {target}."

    # ---------------- Import ----------------
    def import_users(self, path):
        try:
            records = _read_records(path, USER_ALIASES)
        except (OSError, ValueError) as exc:
            log_error("IMPORT_USERS", str(exc))
            return False, _error_text(exc, str(path))
        imported, skipped, errors = 0, 0, []
        for index, rec in enumerate(records, start=1):
            if rec is None:
                skipped += 1
                errors.append(f"record {index}: not a valid object")
                continue
            ok, msg = user_service.register_user(
                rec.get("student_id", ""), rec.get("name", ""), rec.get("password", ""), rec.get("tel") or None
            )
            if ok:
                imported += 1
                if rec.get("is_admin", "").lower() in ("1", "true", "yes", "y"):
                    user_service.set_admin_flag(rec["student_id"], True)
            else:
                skipped += 1
                errors.append(f"record {index}: {msg}")
        log_operation("IMPORT_USERS", _actor(), f"imported {imported}, skipped {skipped} from {path}")
        return True, self._summary("User import finished", imported, skipped, errors)

    def import_books(self, path):
        try:
            records = _read_records(path, BOOK_ALIASES)
        except (OSError, ValueError) as exc:
            log_error("IMPORT_BOOKS", str(exc))
            return False, _error_text(exc, str(path))
        imported, skipped, errors = 0, 0, []
        for index, rec in enumerate(records, start=1):
            if rec is None:
                skipped += 1
                errors.append(f"record {index}: not a valid object")
                continue
            stock_text = rec.get("num_storage", "") or "0"
            if not stock_text.isdigit():
                skipped += 1
                errors.append(f"record {index}: stock quantity must be a non-negative integer")
                continue
            ok, msg = book_service.add_book(
                rec.get("book_name", ""), rec.get("book_id", ""), rec.get("auth", ""),
                rec.get("category") or None, rec.get("publisher") or None,
                rec.get("publish_time") or None, int(stock_text),
            )
            if ok:
                imported += 1
            else:
                skipped += 1
                errors.append(f"record {index}: {msg}")
        log_operation("IMPORT_BOOKS", _actor(), f"imported {imported}, skipped {skipped} from {path}")
        return True, self._summary("Book import finished", imported, skipped, errors)

    @staticmethod
    def _summary(title, imported, skipped, errors) -> str:
        lines = [f"{title}: {imported} imported, {skipped} skipped."]
        lines += [f"  - {e}" for e in errors[:5]]
        if len(errors) > 5:
            lines.append(f"  ... and {len(errors) - 5} more problem(s).")
        return "\n".join(lines)

    # ---------------- Backup & recovery ----------------
    def backup_database(self):
        try:
            os.makedirs(BACKUP_DIR, exist_ok=True)
            dest = os.path.join(BACKUP_DIR, f"library_backup_{datetime.now():%Y%m%d_%H%M%S}.db")
            db_manager.backup_to(dest)
        except (sqlite3.Error, OSError, DatabaseError) as exc:
            log_error("BACKUP", str(exc))
            return False, _error_text(exc, BACKUP_DIR)
        log_operation("BACKUP", _actor(), f"database backed up to {dest}")
        return True, f"Backup saved to {dest}"

    def restore_database(self, backup_path):
        try:
            db_manager.restore_from(backup_path)
        except (sqlite3.Error, OSError, ValueError, DatabaseError) as exc:
            log_error("RESTORE", str(exc))
            return False, _error_text(exc, str(backup_path))
        log_operation("RESTORE", _actor(), f"database restored from {backup_path}")
        return True, f"Database restored from {backup_path}."

    def list_backups(self) -> list:
        try:
            names = [n for n in os.listdir(BACKUP_DIR) if n.startswith("library_backup_") and n.endswith(".db")]
        except OSError:
            return []
        return [os.path.join(BACKUP_DIR, n) for n in sorted(names, reverse=True)]


class AutoBackupScheduler:
    """Runs data_service.backup_database() periodically in a daemon thread."""

    def __init__(self, interval_hours: float) -> None:
        self.interval_hours = interval_hours
        self._stop_event = threading.Event()
        self._thread = None

    def start(self) -> None:
        if self._thread is not None:
            return
        self._thread = threading.Thread(target=self._run, name="auto-backup", daemon=True)
        self._thread.start()

    def _run(self) -> None:
        interval = self.interval_hours * 3600
        while not self._stop_event.wait(interval):
            ok, msg = data_service.backup_database()
            log_system_event("AUTO_BACKUP", msg)

    def stop(self) -> None:
        self._stop_event.set()


data_service = DataService()
auto_backup = AutoBackupScheduler(AUTO_BACKUP_INTERVAL_HOURS)
