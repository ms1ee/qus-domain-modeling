"""Import and export of user and book data (JSON and CSV)."""
import csv
import datetime
import json
import os
import re

from config.settings import FILE_PATHS, ensure_directories
from services.auth_service import auth_service
from services.book_service import book_service
from services.user_service import user_service
from utils.logger import log_error, log_operation

USER_EXPORT_FIELDS = ["StudentId", "Name", "IsAdmin", "tel", "CreateTime"]
BOOK_EXPORT_FIELDS = [
    "BookName", "BookId", "Auth", "Category", "Publisher", "PublishTime",
    "NumStorage", "NumCanBorrow", "NumBookinged",
]


def _default_path(name: str, extension: str) -> str:
    ensure_directories()
    stamp = datetime.datetime.now().strftime("%Y%m%d_%H%M%S")
    return os.path.join(FILE_PATHS["export_dir"], f"{name}_{stamp}.{extension}")


def _read_records(path) -> list:
    """Read a JSON or CSV file into a list of dictionaries. Raises on failure."""
    extension = os.path.splitext(path)[1].lower()
    if extension == ".json":
        with open(path, "r", encoding="utf-8") as handle:
            data = json.load(handle)
        if isinstance(data, dict):
            for key in ("books", "users", "data", "records"):
                if isinstance(data.get(key), list):
                    data = data[key]
                    break
        if not isinstance(data, list):
            raise ValueError("JSON file must contain a list of records.")
        return data
    if extension == ".csv":
        with open(path, "r", encoding="utf-8-sig", newline="") as handle:
            return list(csv.DictReader(handle))
    raise ValueError("Unsupported file type. Use .json or .csv.")


def _normalize(record) -> dict:
    if not isinstance(record, dict):
        return {}
    return {re.sub(r"[\s_]", "", str(key)).lower(): value for key, value in record.items() if key is not None}


def _pick(record: dict, *keys) -> str:
    for key in keys:
        value = record.get(key)
        if value is not None and str(value).strip() != "":
            return str(value).strip()
    return ""


class IOService:
    """Exports user/book data and imports records from JSON or CSV files."""

    def export_users_csv(self, path=None):
        """Export users (without password hashes) to CSV. Returns the path or None."""
        target = path or _default_path("users", "csv")
        users = user_service.get_all_users()
        try:
            with open(target, "w", newline="", encoding="utf-8") as handle:
                writer = csv.DictWriter(handle, fieldnames=USER_EXPORT_FIELDS, extrasaction="ignore")
                writer.writeheader()
                writer.writerows(users)
        except (OSError, csv.Error) as exc:
            log_error("EXPORT_USERS", str(exc))
            return None
        log_operation("EXPORT", auth_service.current_student_id(), f"users exported to {target}")
        return target

    def export_books_json(self, path=None):
        """Export all books to a JSON file. Returns the path or None."""
        target = path or _default_path("books", "json")
        books = book_service.get_all_books()
        try:
            with open(target, "w", encoding="utf-8") as handle:
                json.dump(books, handle, ensure_ascii=False, indent=2, default=str)
        except (OSError, TypeError, ValueError) as exc:
            log_error("EXPORT_BOOKS", str(exc))
            return None
        log_operation("EXPORT", auth_service.current_student_id(), f"books exported to {target}")
        return target

    def export_books_csv(self, path=None):
        """Export all books to a CSV file. Returns the path or None."""
        target = path or _default_path("books", "csv")
        books = book_service.get_all_books()
        try:
            with open(target, "w", newline="", encoding="utf-8") as handle:
                writer = csv.DictWriter(handle, fieldnames=BOOK_EXPORT_FIELDS, extrasaction="ignore")
                writer.writeheader()
                writer.writerows(books)
        except (OSError, csv.Error) as exc:
            log_error("EXPORT_BOOKS", str(exc))
            return None
        log_operation("EXPORT", auth_service.current_student_id(), f"books exported to {target}")
        return target

    def _read_or_message(self, path):
        """Return (records, None) or (None, error message)."""
        try:
            return _read_records(path), None
        except FileNotFoundError:
            return None, "File not found. Check the path and try again."
        except PermissionError:
            return None, "Permission denied while reading the file."
        except UnicodeDecodeError:
            return None, "File encoding is not supported. Use UTF-8."
        except json.JSONDecodeError:
            return None, "The JSON file is malformed."
        except (ValueError, OSError) as exc:
            log_error("IMPORT_READ", str(exc))
            return None, f"Could not read the file: {exc}"

    def import_books(self, path):
        records, error = self._read_or_message(path)
        if error:
            return False, error
        added = 0
        errors = []
        for index, record in enumerate(records, start=1):
            norm = _normalize(record)
            if not norm:
                errors.append(f"Row {index}: not a valid record")
                continue
            ok, message = book_service.add_book(
                book_name=_pick(norm, "bookname", "title", "name"),
                book_id=_pick(norm, "bookid", "id", "isbn"),
                auth=_pick(norm, "auth", "author"),
                category=_pick(norm, "category") or None,
                publisher=_pick(norm, "publisher") or None,
                publish_time=_pick(norm, "publishtime", "publishdate") or None,
                num_storage=_pick(norm, "numstorage", "stock", "storage") or 0,
            )
            if ok:
                added += 1
            else:
                errors.append(f"Row {index}: {message}")
        summary = f"Import finished: {added} book(s) added, {len(errors)} rejected."
        for line in errors[:5]:
            summary += f"\n  {line}"
        if len(errors) > 5:
            summary += f"\n  ... and {len(errors) - 5} more"
        log_operation("IMPORT_BOOKS", auth_service.current_student_id(), f"{added} added from {path}")
        return True, summary

    def import_users(self, path):
        records, error = self._read_or_message(path)
        if error:
            return False, error
        added = 0
        errors = []
        for index, record in enumerate(records, start=1):
            norm = _normalize(record)
            if not norm:
                errors.append(f"Row {index}: not a valid record")
                continue
            sid = _pick(norm, "studentid", "id")
            ok, message = user_service.register_user(
                sid,
                _pick(norm, "name", "username"),
                _pick(norm, "password", "pwd"),
                _pick(norm, "tel", "contact", "phone", "email") or None,
            )
            if not ok:
                errors.append(f"Row {index}: {message}")
                continue
            added += 1
            flag = _pick(norm, "isadmin", "admin", "role").lower()
            if flag in ("1", "true", "yes", "y", "admin"):
                user_service.set_user_role(sid, True)
        summary = f"Import finished: {added} user(s) added, {len(errors)} rejected."
        for line in errors[:5]:
            summary += f"\n  {line}"
        if len(errors) > 5:
            summary += f"\n  ... and {len(errors) - 5} more"
        log_operation("IMPORT_USERS", auth_service.current_student_id(), f"{added} added from {path}")
        return True, summary


io_service = IOService()
