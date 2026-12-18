"""Data import/export service supporting JSON and CSV files."""
import csv
import json
import os
import re
from datetime import datetime

from config.settings import FILE_PATHS
from services.book_service import book_service
from services.common import actor_id
from services.user_service import user_service
from utils.logger import log_error, log_operation

USER_EXPORT_FIELDS = ["StudentId", "Name", "IsAdmin", "tel", "CreateTime", "UpdateTime"]

BOOK_ALIASES = {
    "bookname": "BookName", "title": "BookName",
    "bookid": "BookId", "id": "BookId",
    "auth": "Auth", "author": "Auth",
    "category": "Category",
    "publisher": "Publisher",
    "publishtime": "PublishTime", "publishdate": "PublishTime",
    "numstorage": "NumStorage", "stock": "NumStorage", "quantity": "NumStorage",
}

USER_ALIASES = {
    "studentid": "StudentId", "id": "StudentId",
    "name": "Name",
    "password": "Password",
    "tel": "tel", "contact": "tel", "phone": "tel",
    "isadmin": "IsAdmin", "admin": "IsAdmin",
}


def _clean_path(value):
    text = str(value or "").strip().strip('"').strip("'")
    return os.path.abspath(os.path.expanduser(text)) if text else ""


def _target(path, name, ext):
    cleaned = _clean_path(path)
    if cleaned:
        return cleaned
    stamp = datetime.now().strftime("%Y%m%d_%H%M%S")
    return os.path.join(FILE_PATHS["export_dir"], f"{name}_{stamp}.{ext}")


def _normalize(record, aliases):
    result = {}
    for key, value in record.items():
        canonical = aliases.get(re.sub(r"[\s_\-]", "", str(key)).lower())
        if canonical:
            result[canonical] = value
    return result


def _stock_value(value):
    if value is None or str(value).strip() == "":
        return 0
    try:
        number = float(value)
    except (TypeError, ValueError):
        return value
    return int(number) if number.is_integer() else value


def _read_records(path):
    """Read a JSON or CSV file into a list of dict records. Raises on errors."""
    if not path:
        raise ValueError("No file path was given.")
    ext = os.path.splitext(path)[1].lower()
    if ext == ".json":
        with open(path, "r", encoding="utf-8") as handle:
            data = json.load(handle)
        if isinstance(data, dict):
            for key in ("books", "users", "records", "data"):
                if isinstance(data.get(key), list):
                    data = data[key]
                    break
            else:
                data = [data]
        if not isinstance(data, list):
            raise ValueError("JSON must contain a list of records.")
        return [item for item in data if isinstance(item, dict)]
    if ext == ".csv":
        with open(path, "r", encoding="utf-8-sig", newline="") as handle:
            return list(csv.DictReader(handle))
    raise ValueError("Unsupported file type. Use .json or .csv.")


class FileService:
    """Exports user and book data and imports records from JSON/CSV files."""

    @staticmethod
    def _summary(kind, total, added, errors):
        if total == 0:
            return False, "The file contains no records."
        message = f"Imported {added} of {total} {kind}."
        if errors:
            message += " Failed: " + "; ".join(errors[:5]) + (" ..." if len(errors) > 5 else "")
        return added > 0, message

    def export_users_csv(self, path=None):
        """Export user data (without passwords) to CSV. Returns the path or None."""
        target = _target(path, "users", "csv")
        try:
            users = user_service.get_all_users()
            os.makedirs(os.path.dirname(target), exist_ok=True)
            with open(target, "w", encoding="utf-8", newline="") as handle:
                writer = csv.DictWriter(handle, fieldnames=USER_EXPORT_FIELDS, extrasaction="ignore")
                writer.writeheader()
                writer.writerows(users)
        except Exception as exc:
            log_error("export_users_csv", f"{type(exc).__name__}: {exc}")
            return None
        log_operation("EXPORT", actor_id(), f"users exported to {target}")
        return target

    def export_books_json(self, path=None):
        """Export book data to JSON. Returns the path or None."""
        target = _target(path, "books", "json")
        try:
            books = book_service.get_all_books()
            os.makedirs(os.path.dirname(target), exist_ok=True)
            with open(target, "w", encoding="utf-8") as handle:
                json.dump(books, handle, ensure_ascii=False, indent=2, default=str)
        except Exception as exc:
            log_error("export_books_json", f"{type(exc).__name__}: {exc}")
            return None
        log_operation("EXPORT", actor_id(), f"books exported to {target}")
        return target

    def import_books(self, path):
        """Import books from a JSON or CSV file. Returns (bool, str)."""
        try:
            records = _read_records(_clean_path(path))
        except FileNotFoundError:
            return False, "File not found. Please check the path."
        except PermissionError:
            return False, "Permission denied while reading the file."
        except (OSError, ValueError, UnicodeDecodeError):
            return False, "The file could not be parsed. Use a JSON list or a CSV file with headers."
        added, errors = 0, []
        for index, raw in enumerate(records, start=1):
            rec = _normalize(raw, BOOK_ALIASES)
            ok, message = book_service.add_book(
                rec.get("BookName", ""),
                rec.get("BookId", ""),
                rec.get("Auth", ""),
                rec.get("Category"),
                rec.get("Publisher"),
                rec.get("PublishTime"),
                _stock_value(rec.get("NumStorage")),
            )
            if ok:
                added += 1
            else:
                errors.append(f"record {index}: {message}")
        return self._summary("book(s)", len(records), added, errors)

    def import_users(self, path):
        """Import users from a JSON or CSV file. Returns (bool, str)."""
        try:
            records = _read_records(_clean_path(path))
        except FileNotFoundError:
            return False, "File not found. Please check the path."
        except PermissionError:
            return False, "Permission denied while reading the file."
        except (OSError, ValueError, UnicodeDecodeError):
            return False, "The file could not be parsed. Use a JSON list or a CSV file with headers."
        added, errors = 0, []
        for index, raw in enumerate(records, start=1):
            rec = _normalize(raw, USER_ALIASES)
            sid = str(rec.get("StudentId") or "").strip()
            ok, message = user_service.register_user(
                sid,
                rec.get("Name", ""),
                rec.get("Password", ""),
                rec.get("tel"),
            )
            if ok:
                added += 1
                if str(rec.get("IsAdmin") or "0").strip().lower() in ("1", "true", "yes", "y"):
                    user_service.set_privilege(sid, True)
            else:
                errors.append(f"record {index}: {message}")
        return self._summary("user(s)", len(records), added, errors)


file_service = FileService()
