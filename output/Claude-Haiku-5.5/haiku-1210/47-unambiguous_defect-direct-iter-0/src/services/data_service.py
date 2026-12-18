"""Batch import and export of users (CSV) and books (JSON), plus JSON/CSV import."""
import csv
import json
import os
import re
from datetime import datetime

from config.settings import FILE_PATHS
from services.book_service import book_service
from services.user_service import user_service
from utils.logger import log_error, log_operation

_BOOK_ALIASES = {
    "bookname": "BookName", "title": "BookName",
    "bookid": "BookId", "id": "BookId", "isbn": "BookId",
    "auth": "Auth", "author": "Auth",
    "category": "Category",
    "publisher": "Publisher",
    "publishtime": "PublishTime", "publicationtime": "PublishTime",
    "publishdate": "PublishTime", "publicationdate": "PublishTime",
    "numstorage": "NumStorage", "stock": "NumStorage", "quantity": "NumStorage",
}

_USER_ALIASES = {
    "studentid": "StudentId", "sid": "StudentId", "id": "StudentId",
    "name": "Name",
    "password": "Password", "pwd": "Password",
    "tel": "tel", "phone": "tel", "contact": "tel", "telephone": "tel", "email": "tel",
    "isadmin": "IsAdmin", "admin": "IsAdmin",
}

_USER_EXPORT_FIELDS = ["StudentId", "Name", "IsAdmin", "tel", "CreateTime", "UpdateTime"]


def _default_path(name, extension):
    stamp = datetime.now().strftime("%Y%m%d_%H%M%S")
    return os.path.join(FILE_PATHS["export_dir"], f"{name}_{stamp}.{extension}")


def _normalize(record, alias_map):
    result = {}
    for key, value in record.items():
        if key is None:
            continue
        normalized_key = re.sub(r"[\s_\-]", "", str(key)).lower()
        target = alias_map.get(normalized_key)
        if target and target not in result:
            result[target] = "" if value is None else str(value).strip()
    return result


def _read_records(file_path):
    """Read a JSON or CSV file into a list of dicts. Raises on malformed content."""
    extension = os.path.splitext(file_path)[1].lower()
    if extension == ".json":
        with open(file_path, "r", encoding="utf-8") as handle:
            data = json.load(handle)
        if isinstance(data, dict):
            for key in ("books", "users", "records", "data"):
                if isinstance(data.get(key), list):
                    data = data[key]
                    break
            else:
                raise ValueError("JSON must contain a list of records.")
        if not isinstance(data, list):
            raise ValueError("JSON must contain a list of records.")
        return [item for item in data if isinstance(item, dict)]
    if extension == ".csv":
        with open(file_path, "r", encoding="utf-8-sig", newline="") as handle:
            return list(csv.DictReader(handle))
    raise ValueError("Unsupported file type. Use a .json or .csv file.")


class DataService:
    """Import and export operations for users and books."""

    def export_users_csv(self, file_path=None):
        """Export users to CSV (passwords are never exported). Returns the path or None."""
        path = file_path or _default_path("users", "csv")
        try:
            users = user_service.get_all_users()
            os.makedirs(os.path.dirname(os.path.abspath(path)), exist_ok=True)
            with open(path, "w", newline="", encoding="utf-8") as handle:
                writer = csv.DictWriter(handle, fieldnames=_USER_EXPORT_FIELDS, extrasaction="ignore")
                writer.writeheader()
                for user in users:
                    writer.writerow({field: ("" if user.get(field) is None else user.get(field))
                                     for field in _USER_EXPORT_FIELDS})
            log_operation("EXPORT_USERS", "SYSTEM", f"{len(users)} users -> {path}")
            return path
        except (OSError, csv.Error, ValueError) as exc:
            log_error("export_users", str(exc))
            return None

    def export_books_json(self, file_path=None):
        """Export all books to JSON. Returns the path or None."""
        path = file_path or _default_path("books", "json")
        try:
            books = book_service.get_all_books()
            os.makedirs(os.path.dirname(os.path.abspath(path)), exist_ok=True)
            with open(path, "w", encoding="utf-8") as handle:
                json.dump(books, handle, ensure_ascii=False, indent=2)
            log_operation("EXPORT_BOOKS", "SYSTEM", f"{len(books)} books -> {path}")
            return path
        except (OSError, TypeError, ValueError) as exc:
            log_error("export_books", str(exc))
            return None

    def import_books(self, file_path):
        """Import books from JSON or CSV. Returns (bool, summary)."""
        try:
            records = _read_records(file_path)
        except FileNotFoundError:
            return False, f"File not found: {file_path}"
        except PermissionError:
            return False, "Permission denied while reading the file."
        except (OSError, ValueError, UnicodeDecodeError, csv.Error) as exc:
            log_error("import_books", str(exc))
            return False, f"Could not parse the file: {exc}"

        imported, errors = 0, []
        for index, raw in enumerate(records, start=1):
            rec = _normalize(raw, _BOOK_ALIASES)
            ok, message = book_service.add_book(
                rec.get("BookName", ""), rec.get("BookId", ""), rec.get("Auth", ""),
                rec.get("Category") or None, rec.get("Publisher") or None,
                rec.get("PublishTime") or None, rec.get("NumStorage") or 0,
            )
            if ok:
                imported += 1
            else:
                errors.append(f"record {index}: {message}")
        summary = f"Imported {imported} of {len(records)} book record(s)."
        if errors:
            summary += " Skipped: " + "; ".join(errors[:5]) + (" ..." if len(errors) > 5 else "")
        log_operation("IMPORT_BOOKS", "SYSTEM", f"{imported} imported from {file_path}")
        return (imported > 0 or not records), summary

    def import_users(self, file_path):
        """Import users from JSON or CSV. Passwords are hashed on import. Returns (bool, summary)."""
        try:
            records = _read_records(file_path)
        except FileNotFoundError:
            return False, f"File not found: {file_path}"
        except PermissionError:
            return False, "Permission denied while reading the file."
        except (OSError, ValueError, UnicodeDecodeError, csv.Error) as exc:
            log_error("import_users", str(exc))
            return False, f"Could not parse the file: {exc}"

        imported, errors = 0, []
        for index, raw in enumerate(records, start=1):
            rec = _normalize(raw, _USER_ALIASES)
            is_admin = rec.get("IsAdmin", "").lower() in ("1", "y", "yes", "true")
            ok, message = user_service.create_user_by_admin(
                rec.get("StudentId", ""), rec.get("Name", ""), rec.get("Password", ""),
                rec.get("tel") or None, 1 if is_admin else 0,
            )
            if ok:
                imported += 1
            else:
                errors.append(f"record {index}: {message}")
        summary = f"Imported {imported} of {len(records)} user record(s)."
        if errors:
            summary += " Skipped: " + "; ".join(errors[:5]) + (" ..." if len(errors) > 5 else "")
        log_operation("IMPORT_USERS", "SYSTEM", f"{imported} imported from {file_path}")
        return (imported > 0 or not records), summary


data_service = DataService()
