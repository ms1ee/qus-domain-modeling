"""Import and export of user and book data in JSON and CSV formats."""

import csv
import datetime
import json
import os
import re

from config.settings import FILE_PATHS, ensure_directories
from services.book_service import book_service
from services.user_service import user_service
from utils.logger import log_error, log_operation

BOOK_EXPORT_FIELDS = [
    "BookName", "BookId", "Auth", "Category", "Publisher", "PublishTime",
    "NumStorage", "NumCanBorrow", "NumBookinged",
]
USER_EXPORT_FIELDS = ["StudentId", "Name", "IsAdmin", "tel", "CreateTime"]

BOOK_FIELD_MAP = {
    "bookid": "book_id",
    "bookname": "book_name",
    "title": "book_name",
    "auth": "auth",
    "author": "auth",
    "category": "category",
    "publisher": "publisher",
    "publishtime": "publish_time",
    "publishdate": "publish_time",
    "numstorage": "num_storage",
    "stock": "num_storage",
    "quantity": "num_storage",
}

USER_FIELD_MAP = {
    "studentid": "student_id",
    "name": "name",
    "password": "password",
    "tel": "tel",
    "contact": "tel",
    "isadmin": "is_admin",
    "admin": "is_admin",
}


def _default_path(prefix, extension):
    ensure_directories()
    stamp = datetime.datetime.now().strftime("%Y%m%d_%H%M%S")
    return os.path.join(FILE_PATHS["export_dir"], f"{prefix}_{stamp}.{extension}")


def _opt(value):
    if value is None:
        return None
    text = str(value).strip()
    return text if text else None


def _to_bool(value):
    if isinstance(value, bool):
        return value
    if isinstance(value, (int, float)):
        return int(value) == 1
    return str(value or "").strip().lower() in ("1", "true", "yes", "y", "admin")


def _normalize(record, field_map):
    result = {}
    for key, value in record.items():
        if key is None:
            continue
        canonical = field_map.get(re.sub(r"[\s_\-]", "", str(key)).lower())
        if canonical and canonical not in result:
            result[canonical] = value.strip() if isinstance(value, str) else value
    return result


def _load_records(path, field_map):
    """Read records from a .json or .csv file. Raises OSError or ValueError on failure."""
    extension = os.path.splitext(path)[1].lower()
    if extension == ".json":
        with open(path, "r", encoding="utf-8") as handle:
            data = json.load(handle)
        if isinstance(data, dict):
            for key in ("books", "users", "records", "data"):
                if isinstance(data.get(key), list):
                    data = data[key]
                    break
        if not isinstance(data, list):
            raise ValueError("the JSON file must contain a list of records")
        raw_records = [item for item in data if isinstance(item, dict)]
    elif extension == ".csv":
        with open(path, "r", newline="", encoding="utf-8-sig") as handle:
            raw_records = list(csv.DictReader(handle))
    else:
        raise ValueError("unsupported file type; use .json or .csv")
    return [_normalize(record, field_map) for record in raw_records]


def _book_to_record(book):
    return {
        "BookName": book.book_name,
        "BookId": book.book_id,
        "Auth": book.author,
        "Category": book.category,
        "Publisher": book.publisher,
        "PublishTime": book.publish_time,
        "NumStorage": book.num_storage,
        "NumCanBorrow": book.num_can_borrow,
        "NumBookinged": book.num_bookinged,
    }


class DataIOService:
    # ----- export -----
    def export_users_csv(self, path=None):
        """Export user data (without password hashes) as CSV. Returns the path or None."""
        target = path or _default_path("users", "csv")
        try:
            users = user_service.get_all_users()
            with open(target, "w", newline="", encoding="utf-8-sig") as handle:
                writer = csv.writer(handle)
                writer.writerow(USER_EXPORT_FIELDS)
                for user in users:
                    writer.writerow([
                        user.student_id,
                        user.name,
                        1 if user.is_admin else 0,
                        user.tel or "",
                        user.create_time or "",
                    ])
            log_operation("export", "admin", f"users csv -> {target}")
            return target
        except OSError as exc:
            log_error("export users", str(exc))
            return None

    def export_books_json(self, path=None):
        """Export book data as JSON. Returns the path or None."""
        target = path or _default_path("books", "json")
        try:
            records = [_book_to_record(book) for book in book_service.get_all_books()]
            with open(target, "w", encoding="utf-8") as handle:
                json.dump(records, handle, ensure_ascii=False, indent=2)
            log_operation("export", "admin", f"books json -> {target}")
            return target
        except OSError as exc:
            log_error("export books", str(exc))
            return None

    def export_books_csv(self, path=None):
        """Export book data as CSV. Returns the path or None."""
        target = path or _default_path("books", "csv")
        try:
            books = book_service.get_all_books()
            with open(target, "w", newline="", encoding="utf-8-sig") as handle:
                writer = csv.DictWriter(handle, fieldnames=BOOK_EXPORT_FIELDS)
                writer.writeheader()
                for book in books:
                    writer.writerow(_book_to_record(book))
            log_operation("export", "admin", f"books csv -> {target}")
            return target
        except OSError as exc:
            log_error("export books", str(exc))
            return None

    # ----- import -----
    @staticmethod
    def _file_error(exc):
        if isinstance(exc, FileNotFoundError):
            return "File not found. Please check the path."
        if isinstance(exc, PermissionError):
            return "Permission denied while reading the file."
        return f"Cannot read the file: {exc}"

    def import_users(self, path):
        """Import users from JSON or CSV. Passwords in the file are plain text and get hashed.

        Returns (bool success, str summary).
        """
        try:
            records = _load_records(path, USER_FIELD_MAP)
        except (OSError, ValueError) as exc:
            log_error("import users", str(exc))
            if isinstance(exc, OSError):
                return False, self._file_error(exc)
            return False, f"Invalid file content: {exc}"

        added = 0
        errors = []
        for index, record in enumerate(records, start=1):
            password = record.get("password")
            if password is None or str(password) == "":
                errors.append(f"row {index}: password missing")
                continue
            ok, message = user_service.register_user(
                str(record.get("student_id") or ""),
                str(record.get("name") or ""),
                str(password),
                _opt(record.get("tel")),
            )
            if not ok:
                errors.append(f"row {index}: {message}")
                continue
            if _to_bool(record.get("is_admin")):
                user_service.set_user_role(str(record.get("student_id")).strip(), True)
            added += 1
        summary = f"Imported {added} user(s); {len(errors)} record(s) failed."
        for error in errors[:10]:
            summary += f"\n  - {error}"
        log_operation("import", "admin", f"users added={added} failed={len(errors)}")
        return True, summary

    def import_books(self, path):
        """Import books from JSON or CSV. Returns (bool success, str summary)."""
        try:
            records = _load_records(path, BOOK_FIELD_MAP)
        except (OSError, ValueError) as exc:
            log_error("import books", str(exc))
            if isinstance(exc, OSError):
                return False, self._file_error(exc)
            return False, f"Invalid file content: {exc}"

        added = 0
        errors = []
        for index, record in enumerate(records, start=1):
            stock = record.get("num_storage")
            ok, message = book_service.add_book(
                book_name=str(record.get("book_name") or ""),
                book_id=str(record.get("book_id") or ""),
                auth=str(record.get("auth") or ""),
                category=_opt(record.get("category")),
                publisher=_opt(record.get("publisher")),
                publish_time=_opt(record.get("publish_time")),
                num_storage=0 if stock in (None, "") else stock,
            )
            if ok:
                added += 1
            else:
                errors.append(f"row {index}: {message}")
        summary = f"Imported {added} book(s); {len(errors)} record(s) failed or skipped."
        for error in errors[:10]:
            summary += f"\n  - {error}"
        log_operation("import", "admin", f"books added={added} failed={len(errors)}")
        return True, summary


data_io_service = DataIOService()
