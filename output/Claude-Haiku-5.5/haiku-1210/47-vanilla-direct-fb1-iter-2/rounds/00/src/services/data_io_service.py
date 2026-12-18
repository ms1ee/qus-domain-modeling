"""Import and export of user and book data in JSON and CSV formats."""
import csv
import json
import os
import re

from services.book_service import book_service
from services.user_service import user_service
from utils.logger import log_operation

BOOK_EXPORT_FIELDS = ["BookName", "BookId", "Auth", "Category", "Publisher", "PublishTime",
                      "NumStorage", "NumCanBorrow", "NumBookinged"]
USER_EXPORT_FIELDS = ["StudentId", "Name", "IsAdmin", "tel", "CreateTime"]

BOOK_ALIASES = {
    "bookname": "book_name", "title": "book_name",
    "bookid": "book_id", "id": "book_id",
    "auth": "auth", "author": "auth",
    "category": "category",
    "publisher": "publisher",
    "publishtime": "publish_time", "publicationtime": "publish_time", "publishdate": "publish_time",
    "numstorage": "num_storage", "stock": "num_storage", "stockquantity": "num_storage",
    "quantity": "num_storage",
}
USER_ALIASES = {
    "studentid": "student_id", "id": "student_id",
    "name": "name",
    "password": "password",
    "tel": "tel", "contact": "tel", "phone": "tel",
    "isadmin": "is_admin", "admin": "is_admin",
}


class DataFormatError(ValueError):
    """Raised when an import file has an unsupported structure."""


def _normalize_key(key) -> str:
    return re.sub(r"[\s_\-]", "", str(key)).lower()


def _map_record(record, aliases) -> dict:
    mapped = {}
    for key, value in record.items():
        target = aliases.get(_normalize_key(key))
        if target:
            mapped[target] = value
    return mapped


def _file_error(exc) -> str:
    if isinstance(exc, DataFormatError):
        return str(exc)
    if isinstance(exc, FileNotFoundError):
        return "File not found. Check the path and try again."
    if isinstance(exc, PermissionError):
        return "Permission denied while accessing the file."
    if isinstance(exc, (json.JSONDecodeError, UnicodeDecodeError, csv.Error)):
        return "The file content could not be parsed. Check the file format."
    if isinstance(exc, OSError):
        return "A file operation failed. Check the path and permissions."
    return "The file could not be processed."


class DataIOService:
    """Handles data import/export. Methods return (bool success, str message)."""

    def _read_records(self, path) -> list:
        ext = os.path.splitext(path)[1].lower()
        with open(path, "r", encoding="utf-8-sig", newline="") as handle:
            if ext == ".json":
                data = json.load(handle)
                if isinstance(data, dict):
                    data = next((v for v in data.values() if isinstance(v, list)), None)
            elif ext == ".csv":
                data = list(csv.DictReader(handle))
            else:
                raise DataFormatError("Unsupported file type. Use .json or .csv.")
        if not isinstance(data, list):
            raise DataFormatError("The file must contain a list of records.")
        return data

    def _write_records(self, path, fields, rows) -> None:
        ext = os.path.splitext(path)[1].lower()
        if ext not in (".json", ".csv"):
            raise DataFormatError("Unsupported file type. Use .json or .csv.")
        os.makedirs(os.path.dirname(os.path.abspath(path)), exist_ok=True)
        records = [{field: row.get(field) for field in fields} for row in rows]
        if ext == ".json":
            with open(path, "w", encoding="utf-8") as handle:
                json.dump(records, handle, ensure_ascii=False, indent=2)
        else:
            with open(path, "w", encoding="utf-8-sig", newline="") as handle:
                writer = csv.DictWriter(handle, fieldnames=fields)
                writer.writeheader()
                writer.writerows(records)

    def export_books(self, path):
        try:
            rows = book_service.get_all_books()
            self._write_records(path, BOOK_EXPORT_FIELDS, rows)
        except (OSError, ValueError) as exc:
            return False, _file_error(exc)
        log_operation("export_books", None, f"{len(rows)} records to {path}")
        return True, f"Exported {len(rows)} book record(s) to {path}."

    def export_users(self, path):
        """Export user accounts (password hashes are never exported)."""
        try:
            rows = user_service.get_all_users()
            self._write_records(path, USER_EXPORT_FIELDS, rows)
        except (OSError, ValueError) as exc:
            return False, _file_error(exc)
        log_operation("export_users", None, f"{len(rows)} records to {path}")
        return True, f"Exported {len(rows)} user record(s) to {path}."

    def import_books(self, path):
        try:
            records = self._read_records(path)
        except (OSError, ValueError, csv.Error) as exc:
            return False, _file_error(exc)
        if not records:
            return False, "The file contains no records."
        imported, failures = 0, []
        for index, record in enumerate(records, start=1):
            if not isinstance(record, dict):
                failures.append(f"record {index}: not an object")
                continue
            data = _map_record(record, BOOK_ALIASES)
            num = data.get("num_storage")
            if num in (None, ""):
                num = 0
            publish = data.get("publish_time") or None
            success, message = book_service.add_book(
                data.get("book_name"), data.get("book_id"), data.get("auth"),
                data.get("category") or None, data.get("publisher") or None, publish, num)
            if success:
                imported += 1
            else:
                failures.append(f"record {index} ({data.get('book_id', '?')}): {message}")
        log_operation("import_books", None, f"file={path} imported={imported} failed={len(failures)}")
        summary = f"Imported {imported} of {len(records)} book record(s)."
        if failures:
            summary += " Failures: " + "; ".join(failures[:5])
            if len(failures) > 5:
                summary += f" (and {len(failures) - 5} more)"
        return len(failures) == 0, summary

    def import_users(self, path):
        try:
            records = self._read_records(path)
        except (OSError, ValueError, csv.Error) as exc:
            return False, _file_error(exc)
        if not records:
            return False, "The file contains no records."
        imported, failures = 0, []
        for index, record in enumerate(records, start=1):
            if not isinstance(record, dict):
                failures.append(f"record {index}: not an object")
                continue
            data = _map_record(record, USER_ALIASES)
            success, message = user_service.register_user(
                data.get("student_id"), data.get("name"), data.get("password") or "",
                data.get("tel") or None)
            if not success:
                failures.append(f"record {index} ({data.get('student_id', '?')}): {message}")
                continue
            imported += 1
            flag = str(data.get("is_admin", "")).strip().lower()
            if flag in ("1", "true", "yes", "y"):
                user_service.set_user_role(data.get("student_id"), True)
        log_operation("import_users", None, f"file={path} imported={imported} failed={len(failures)}")
        summary = f"Imported {imported} of {len(records)} user record(s)."
        if failures:
            summary += " Failures: " + "; ".join(failures[:5])
            if len(failures) > 5:
                summary += f" (and {len(failures) - 5} more)"
        return len(failures) == 0, summary


data_io_service = DataIOService()
