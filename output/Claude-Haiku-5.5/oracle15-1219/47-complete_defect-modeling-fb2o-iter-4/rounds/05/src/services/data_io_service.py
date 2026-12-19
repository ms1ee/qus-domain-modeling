"""Batch import/export of users and books in JSON and CSV formats."""
import csv
import json
import os
import re
from datetime import datetime

from config.settings import FILE_PATHS
from services.book_service import book_service
from services.user_service import user_service
from utils.errors import DatabaseError
from utils.logger import log_error, log_operation

BOOK_FIELD_ALIASES = {
    "bookid": "book_id",
    "bookname": "book_name",
    "title": "book_name",
    "booktitle": "book_name",
    "author": "author",
    "auth": "author",
    "category": "category",
    "publisher": "publisher",
    "publishtime": "publish_time",
    "publishdate": "publish_time",
    "numstorage": "num_storage",
    "stock": "num_storage",
    "stockquantity": "num_storage",
    "quantity": "num_storage",
}

USER_FIELD_ALIASES = {
    "studentid": "student_id",
    "id": "student_id",
    "name": "name",
    "password": "password",
    "tel": "tel",
    "contact": "tel",
    "phone": "tel",
    "isadmin": "is_admin",
    "admin": "is_admin",
}


def _normalize_key(key):
    return re.sub(r"[^a-z]", "", str(key).lower())


def _map_record(record, aliases):
    mapped = {}
    for key, value in record.items():
        target = aliases.get(_normalize_key(key))
        if target and target not in mapped:
            mapped[target] = "" if value is None else str(value).strip()
    return mapped


def _load_records(file_path):
    """Load records from a JSON or CSV file. Raises ValueError for unsupported content."""
    extension = os.path.splitext(file_path)[1].lower()
    if extension == ".json":
        with open(file_path, "r", encoding="utf-8-sig") as handle:
            data = json.load(handle)
        if isinstance(data, dict):
            candidates = [value for value in data.values() if isinstance(value, list)]
            if not candidates:
                raise ValueError("The JSON object does not contain a list of records.")
            data = candidates[0]
        if not isinstance(data, list):
            raise ValueError("The JSON root must be a list of records.")
        return [item for item in data if isinstance(item, dict)]
    if extension == ".csv":
        with open(file_path, "r", encoding="utf-8-sig", newline="") as handle:
            return list(csv.DictReader(handle))
    raise ValueError("Unsupported file format. Use a .json or .csv file.")


def _default_path(name, extension):
    stamp = datetime.now().strftime("%Y%m%d_%H%M%S")
    return os.path.join(FILE_PATHS["export_dir"], f"{name}_{stamp}.{extension}")


def _file_error(exc):
    if isinstance(exc, FileNotFoundError):
        return "File not found. Please check the path."
    if isinstance(exc, PermissionError):
        return "Permission denied while accessing the file."
    if isinstance(exc, (json.JSONDecodeError, UnicodeDecodeError)):
        return "The file content is not valid JSON or text encoding."
    return str(exc) or "The file could not be processed."


class DataIOService:
    """Import and export operations."""

    def export_users_csv(self, file_path=None):
        """Export user data (without passwords) as CSV. Returns (bool, message)."""
        path = file_path or _default_path("users", "csv")
        try:
            users = user_service.get_all_users()
            os.makedirs(os.path.dirname(os.path.abspath(path)), exist_ok=True)
            with open(path, "w", encoding="utf-8", newline="") as handle:
                writer = csv.writer(handle)
                writer.writerow(["StudentId", "Name", "IsAdmin", "Tel", "CreateTime", "UpdateTime"])
                for user in users:
                    writer.writerow([user.studentId, user.name, user.isAdmin, user.tel or "",
                                     user.createTime or "", user.updateTime or ""])
        except (OSError, DatabaseError) as exc:
            log_error("export_users_csv", repr(exc))
            return False, _file_error(exc) if isinstance(exc, OSError) else str(exc)
        log_operation("export_users", "admin", f"{len(users)} users exported")
        return True, f"Exported {len(users)} users to {path}"

    def export_books_json(self, file_path=None):
        """Export book data as JSON. Returns (bool, message)."""
        path = file_path or _default_path("books", "json")
        try:
            books = book_service.get_all_books()
            payload = [
                {
                    "book_id": book.bookId,
                    "book_name": book.bookName,
                    "author": book.author,
                    "category": book.category,
                    "publisher": book.publisher,
                    "publish_time": book.publishTime,
                    "num_storage": book.numStorage,
                    "num_can_borrow": book.numCanBorrow,
                    "num_booked": book.numBookinged,
                }
                for book in books
            ]
            os.makedirs(os.path.dirname(os.path.abspath(path)), exist_ok=True)
            with open(path, "w", encoding="utf-8") as handle:
                json.dump(payload, handle, ensure_ascii=False, indent=2)
        except (OSError, DatabaseError) as exc:
            log_error("export_books_json", repr(exc))
            return False, _file_error(exc) if isinstance(exc, OSError) else str(exc)
        log_operation("export_books", "admin", f"{len(books)} books exported")
        return True, f"Exported {len(books)} books to {path}"

    def import_books(self, file_path):
        """Import books from JSON or CSV. Returns (bool, message)."""
        try:
            records = _load_records(file_path)
        except (OSError, ValueError, UnicodeDecodeError) as exc:
            return False, _file_error(exc) if not isinstance(exc, ValueError) or isinstance(exc, json.JSONDecodeError) else str(exc)
        if not records:
            return False, "No book records found in the file."
        success, errors = 0, []
        for index, record in enumerate(records, start=1):
            data = _map_record(record, BOOK_FIELD_ALIASES)
            ok, message = book_service.add_book(
                data.get("book_name", ""),
                data.get("book_id", ""),
                data.get("author", ""),
                data.get("category") or None,
                data.get("publisher") or None,
                data.get("publish_time") or None,
                data.get("num_storage") or "0",
            )
            if ok:
                success += 1
            else:
                errors.append(f"Record {index}: {message}")
        log_operation("import_books", "admin", f"imported={success} failed={len(errors)}")
        summary = f"Import finished: {success} imported, {len(errors)} failed."
        if errors:
            summary += " First errors: " + " | ".join(errors[:3])
        return success > 0, summary

    def import_users(self, file_path):
        """Import users from JSON or CSV. Returns (bool, message)."""
        try:
            records = _load_records(file_path)
        except (OSError, ValueError, UnicodeDecodeError) as exc:
            return False, _file_error(exc) if not isinstance(exc, ValueError) or isinstance(exc, json.JSONDecodeError) else str(exc)
        if not records:
            return False, "No user records found in the file."
        success, errors = 0, []
        for index, record in enumerate(records, start=1):
            data = _map_record(record, USER_FIELD_ALIASES)
            ok, message = user_service.register_user(
                data.get("student_id", ""),
                data.get("name", ""),
                data.get("password", ""),
                data.get("tel") or None,
            )
            if ok and data.get("is_admin", "").lower() in ("1", "true", "yes", "y"):
                user_service.set_user_role(data["student_id"], True)
            if ok:
                success += 1
            else:
                errors.append(f"Record {index}: {message}")
        log_operation("import_users", "admin", f"imported={success} failed={len(errors)}")
        summary = f"Import finished: {success} imported, {len(errors)} failed."
        if errors:
            summary += " First errors: " + " | ".join(errors[:3])
        return success > 0, summary


data_io_service = DataIOService()
