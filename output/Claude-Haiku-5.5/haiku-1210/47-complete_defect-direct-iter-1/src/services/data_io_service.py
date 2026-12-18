"""Import and export of user and book data (JSON and CSV)."""
import csv
import json
import os
from datetime import datetime

from config.settings import FILE_PATHS
from services.book_service import book_service
from services.user_service import user_service
from utils.database import DatabaseError  # noqa: F401  (kept for callers that catch it)
from utils.logger import current_actor, log_error, log_operation

BOOK_ALIASES = {
    "bookname": "BookName", "book_name": "BookName", "title": "BookName",
    "bookid": "BookId", "book_id": "BookId", "id": "BookId",
    "auth": "Auth", "author": "Auth",
    "category": "Category",
    "publisher": "Publisher",
    "publishtime": "PublishTime", "publish_time": "PublishTime",
    "numstorage": "NumStorage", "num_storage": "NumStorage", "stock": "NumStorage", "quantity": "NumStorage",
}
USER_ALIASES = {
    "studentid": "StudentId", "student_id": "StudentId", "id": "StudentId",
    "name": "Name",
    "password": "Password",
    "isadmin": "IsAdmin", "is_admin": "IsAdmin", "admin": "IsAdmin",
    "tel": "tel", "contact": "tel", "phone": "tel",
}
USER_EXPORT_FIELDS = ["StudentId", "Name", "IsAdmin", "tel", "CreateTime", "UpdateTime"]
MAX_REPORTED_FAILURES = 5


def _file_error_message(exc):
    if isinstance(exc, FileNotFoundError):
        return "file or directory not found."
    if isinstance(exc, PermissionError):
        return "permission denied."
    return "file system error."


class DataIOService:
    """Export users to CSV, books to JSON, and import both formats."""

    def _export_path(self, prefix, extension, path):
        if path:
            return path
        directory = FILE_PATHS["export_dir"]
        os.makedirs(directory, exist_ok=True)
        return os.path.join(directory, f"{prefix}_{datetime.now():%Y%m%d_%H%M%S}.{extension}")

    def export_users_csv(self, path=None):
        """Export user accounts (without password hashes) to CSV. Returns (success, message)."""
        try:
            target = self._export_path("users_export", "csv", path)
            users = user_service.get_all_users()
            with open(target, "w", newline="", encoding="utf-8") as handle:
                writer = csv.DictWriter(handle, fieldnames=USER_EXPORT_FIELDS, extrasaction="ignore")
                writer.writeheader()
                for user in users:
                    writer.writerow(user)
        except (OSError, csv.Error) as exc:
            log_error("EXPORT_USERS", str(exc))
            return False, f"Export failed: {_file_error_message(exc)}"
        log_operation("EXPORT_USERS", current_actor(), f"{len(users)} users -> {target}")
        return True, f"Exported {len(users)} user(s) to {target}."

    def export_books_json(self, path=None):
        """Export all book records to JSON. Returns (success, message)."""
        try:
            target = self._export_path("books_export", "json", path)
            books = book_service.get_all_books()
            with open(target, "w", encoding="utf-8") as handle:
                json.dump(books, handle, ensure_ascii=False, indent=2, default=str)
        except (OSError, TypeError, ValueError) as exc:
            log_error("EXPORT_BOOKS", str(exc))
            return False, f"Export failed: {_file_error_message(exc) if isinstance(exc, OSError) else exc}"
        log_operation("EXPORT_BOOKS", current_actor(), f"{len(books)} books -> {target}")
        return True, f"Exported {len(books)} book(s) to {target}."

    @staticmethod
    def _normalize(record, aliases):
        out = {}
        for key, value in record.items():
            if key is None:
                continue
            norm = str(key).strip().lower().replace(" ", "_")
            target = aliases.get(norm)
            if target is None or target in out:
                continue
            if isinstance(value, str):
                value = value.strip()
                if value == "":
                    value = None
            out[target] = value
        return out

    def _load_records(self, path, aliases):
        """Read JSON or CSV records. Returns (records, error_message)."""
        if not path or not os.path.isfile(path):
            return None, "File not found. Please check the path."
        extension = os.path.splitext(path)[1].lower()
        try:
            if extension == ".json":
                with open(path, encoding="utf-8") as handle:
                    data = json.load(handle)
                if isinstance(data, dict):
                    for key in ("books", "users", "records", "data"):
                        if isinstance(data.get(key), list):
                            data = data[key]
                            break
                    else:
                        return None, "JSON file must contain a list of records."
                if not isinstance(data, list):
                    return None, "JSON file must contain a list of records."
                records = [item for item in data if isinstance(item, dict)]
            elif extension == ".csv":
                with open(path, newline="", encoding="utf-8-sig") as handle:
                    records = list(csv.DictReader(handle))
            else:
                return None, "Unsupported file type. Use .json or .csv."
        except (OSError, json.JSONDecodeError, UnicodeDecodeError, csv.Error) as exc:
            log_error("IMPORT_READ", str(exc))
            if isinstance(exc, OSError):
                return None, f"Cannot read file: {_file_error_message(exc)}"
            return None, "Cannot parse the file. Check its format."
        return [self._normalize(record, aliases) for record in records], ""

    def import_books(self, path):
        """Import books from JSON or CSV through the book validation rules. Returns (success, message)."""
        records, error = self._load_records(path, BOOK_ALIASES)
        if records is None:
            return False, error
        added, failures = 0, []
        for index, record in enumerate(records, start=1):
            ok, message = book_service.add_book(
                record.get("BookName"),
                record.get("BookId"),
                record.get("Auth"),
                record.get("Category"),
                record.get("Publisher"),
                record.get("PublishTime"),
                record.get("NumStorage") if record.get("NumStorage") is not None else 0,
            )
            if ok:
                added += 1
            else:
                failures.append(f"record {index}: {message}")
        message = f"Imported {added} of {len(records)} book record(s)."
        if failures:
            message += f" {len(failures)} failed. " + " | ".join(failures[:MAX_REPORTED_FAILURES])
        log_operation("IMPORT_BOOKS", current_actor(), f"{added} added from {path}")
        return True, message

    def import_users(self, path):
        """Import users from JSON or CSV. Passwords in the file are plain text and are hashed on insert."""
        records, error = self._load_records(path, USER_ALIASES)
        if records is None:
            return False, error
        added, failures = 0, []
        for index, record in enumerate(records, start=1):
            sid = "" if record.get("StudentId") is None else str(record.get("StudentId"))
            password = record.get("Password")
            if password is None:
                failures.append(f"record {index}: missing Password")
                continue
            ok, message = user_service.register_user(
                sid,
                "" if record.get("Name") is None else str(record.get("Name")),
                str(password),
                None if record.get("tel") is None else str(record.get("tel")),
            )
            if not ok:
                failures.append(f"record {index}: {message}")
                continue
            added += 1
            flag = str(record.get("IsAdmin") if record.get("IsAdmin") is not None else "0").strip().lower()
            if flag in ("1", "true", "yes", "y"):
                user_service.set_admin(sid, True)
        message = f"Imported {added} of {len(records)} user record(s)."
        if failures:
            message += f" {len(failures)} failed. " + " | ".join(failures[:MAX_REPORTED_FAILURES])
        log_operation("IMPORT_USERS", current_actor(), f"{added} added from {path}")
        return True, message


data_io_service = DataIOService()
