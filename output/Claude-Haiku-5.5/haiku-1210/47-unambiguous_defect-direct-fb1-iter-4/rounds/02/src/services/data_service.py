"""Batch import and export of users and books in JSON and CSV formats."""

import csv
import datetime
import json
import os
import re

from config.settings import FILE_PATHS
from services.book_service import book_service
from services.user_service import user_service
from utils.database import DatabaseError, db_manager
from utils.logger import log_error, log_operation

BOOK_EXPORT_FIELDS = ["BookName", "BookId", "Auth", "Category", "Publisher", "PublishTime",
                      "NumStorage", "NumCanBorrow", "NumBookinged"]
USER_EXPORT_FIELDS = ["StudentId", "Name", "IsAdmin", "tel", "CreateTime"]

BOOK_ALIASES = {
    "bookname": "book_name", "title": "book_name",
    "bookid": "book_id", "id": "book_id", "isbn": "book_id",
    "auth": "auth", "author": "auth",
    "category": "category", "type": "category",
    "publisher": "publisher", "press": "publisher",
    "publishtime": "publish_time", "publicationtime": "publish_time",
    "publishdate": "publish_time", "date": "publish_time",
    "numstorage": "num_storage", "stock": "num_storage", "quantity": "num_storage",
    "storage": "num_storage", "copies": "num_storage",
}

USER_ALIASES = {
    "studentid": "student_id", "studentnumber": "student_id", "id": "student_id",
    "name": "name", "username": "name",
    "password": "password", "pwd": "password",
    "tel": "tel", "phone": "tel", "contact": "tel", "email": "tel",
    "isadmin": "is_admin", "admin": "is_admin", "role": "is_admin",
}


def _normalize_key(key) -> str:
    return re.sub(r"[^a-z]", "", str(key).lower())


def _map_record(record, aliases) -> dict:
    mapped = {}
    for key, value in record.items():
        target = aliases.get(_normalize_key(key))
        if target and target not in mapped:
            mapped[target] = "" if value is None else str(value).strip()
    return mapped


def _read_records(path):
    """Read a JSON or CSV file into a list of dict records, or None on failure."""
    extension = os.path.splitext(path)[1].lower()
    try:
        if extension == ".json":
            with open(path, "r", encoding="utf-8") as handle:
                data = json.load(handle)
            if isinstance(data, dict):
                for value in data.values():
                    if isinstance(value, list):
                        data = value
                        break
            if not isinstance(data, list):
                raise ValueError("JSON file must contain a list of records")
            return [record for record in data if isinstance(record, dict)]
        if extension == ".csv":
            with open(path, "r", encoding="utf-8-sig", newline="") as handle:
                return list(csv.DictReader(handle))
        log_error("import", f"unsupported file type: {path}")
        return None
    except (OSError, ValueError, csv.Error) as exc:
        log_error("import", f"cannot read {path}: {exc}")
        return None


def _write_records(path, rows, fields, file_format) -> bool:
    os.makedirs(os.path.dirname(path) or ".", exist_ok=True)
    if file_format == "json":
        with open(path, "w", encoding="utf-8") as handle:
            json.dump(rows, handle, ensure_ascii=False, indent=2, default=str)
    else:
        with open(path, "w", encoding="utf-8", newline="") as handle:
            writer = csv.DictWriter(handle, fieldnames=fields, extrasaction="ignore")
            writer.writeheader()
            for row in rows:
                writer.writerow(row)
    return True


def _default_path(name, file_format) -> str:
    stamp = datetime.datetime.now().strftime("%Y%m%d_%H%M%S")
    return os.path.join(FILE_PATHS["export_dir"], f"{name}_{stamp}.{file_format}")


def _is_truthy(value) -> bool:
    return str(value).strip().lower() in ("1", "true", "yes", "y", "admin")


class DataService:
    """Import and export of book and user data."""

    def export_books(self, file_format="json", path=None):
        """Export all books. Returns the file path, or None on failure."""
        file_format = file_format.lower()
        if file_format not in ("json", "csv"):
            return None
        try:
            rows = db_manager.execute_query(
                f"SELECT {', '.join(BOOK_EXPORT_FIELDS)} FROM book ORDER BY BookId")
            target = path or _default_path("books", file_format)
            _write_records(target, rows, BOOK_EXPORT_FIELDS, file_format)
        except (OSError, DatabaseError, TypeError, ValueError) as exc:
            log_error("export_books", str(exc))
            return None
        log_operation("export", "system", f"{len(rows)} books exported to {target}")
        return target

    def export_users(self, file_format="csv", path=None):
        """Export user accounts (password hashes are never exported)."""
        file_format = file_format.lower()
        if file_format not in ("json", "csv"):
            return None
        try:
            rows = db_manager.execute_query(
                f"SELECT {', '.join(USER_EXPORT_FIELDS)} FROM user ORDER BY StudentId")
            target = path or _default_path("users", file_format)
            _write_records(target, rows, USER_EXPORT_FIELDS, file_format)
        except (OSError, DatabaseError, TypeError, ValueError) as exc:
            log_error("export_users", str(exc))
            return None
        log_operation("export", "system", f"{len(rows)} users exported to {target}")
        return target

    def import_books(self, path):
        """Import books from a JSON or CSV file. Returns ``(bool, message)``."""
        records = _read_records(path)
        if records is None:
            return False, "The file could not be read. Check the path, format and permissions."
        if not records:
            return False, "The file contains no book records."
        added, failures = 0, []
        for index, record in enumerate(records, start=1):
            data = _map_record(record, BOOK_ALIASES)
            success, message = book_service.add_book(
                book_name=data.get("book_name", ""),
                book_id=data.get("book_id", ""),
                auth=data.get("auth", ""),
                category=data.get("category") or None,
                publisher=data.get("publisher") or None,
                publish_time=data.get("publish_time") or None,
                num_storage=data.get("num_storage") or 0,
            )
            if success:
                added += 1
            else:
                failures.append(f"record {index}: {message}")
        summary = f"Imported {added} of {len(records)} book(s)."
        if failures:
            summary += f" {len(failures)} skipped: " + " | ".join(failures[:5])
            if len(failures) > 5:
                summary += " ..."
        log_operation("import_books", "system", summary)
        return added > 0, summary

    def import_users(self, path):
        """Import users from a JSON or CSV file. Passwords are hashed on import."""
        records = _read_records(path)
        if records is None:
            return False, "The file could not be read. Check the path, format and permissions."
        if not records:
            return False, "The file contains no user records."
        added, failures = 0, []
        for index, record in enumerate(records, start=1):
            data = _map_record(record, USER_ALIASES)
            success, message = user_service.register_user(
                data.get("student_id", ""),
                data.get("name", ""),
                data.get("password", ""),
                data.get("tel") or None,
            )
            if success and _is_truthy(data.get("is_admin", "")):
                user_service.set_role(data.get("student_id", ""), True)
            if success:
                added += 1
            else:
                failures.append(f"record {index}: {message}")
        summary = f"Imported {added} of {len(records)} user(s)."
        if failures:
            summary += f" {len(failures)} skipped: " + " | ".join(failures[:5])
            if len(failures) > 5:
                summary += " ..."
        log_operation("import_users", "system", summary)
        return added > 0, summary


data_service = DataService()
