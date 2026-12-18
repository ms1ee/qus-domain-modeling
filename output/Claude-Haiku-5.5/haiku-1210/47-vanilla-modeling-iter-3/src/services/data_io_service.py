"""Batch import and export of users and books (JSON and CSV)."""
import csv
import io
import json
import os
from datetime import datetime

from config.settings import FILE_PATHS
from services.auth_service import auth_service
from services.book_service import book_service
from services.user_service import user_service
from utils.logger import log_error, log_operation
from utils.validators import clean_text

BOOK_ALIASES = {
    "book_name": ("book_name", "BookName", "title", "Title"),
    "book_id": ("book_id", "BookId", "id", "ID"),
    "auth": ("auth", "Auth", "author", "Author"),
    "category": ("category", "Category"),
    "publisher": ("publisher", "Publisher"),
    "publish_time": ("publish_time", "PublishTime", "publication_time"),
    "num_storage": ("num_storage", "NumStorage", "stock", "stock_quantity"),
}
USER_ALIASES = {
    "student_id": ("student_id", "StudentId", "id"),
    "name": ("name", "Name"),
    "password": ("password", "Password"),
    "tel": ("tel", "Tel", "contact", "Contact"),
}
USER_EXPORT_FIELDS = ["StudentId", "Name", "IsAdmin", "tel", "CreateTime", "UpdateTime"]
BOOK_EXPORT_FIELDS = ["book_name", "book_id", "auth", "category", "publisher", "publish_time", "num_storage"]


def _timestamp():
    return datetime.now().strftime("%Y%m%d_%H%M%S")


def _default_path(prefix, extension):
    return os.path.join(FILE_PATHS["export_dir"], f"{prefix}_{_timestamp()}.{extension}")


def _operator():
    return auth_service.current_student_id() or "system"


def _write_text(path, content):
    try:
        os.makedirs(os.path.dirname(os.path.abspath(path)), exist_ok=True)
        with open(path, "w", encoding="utf-8", newline="") as handle:
            handle.write(content)
    except PermissionError:
        log_error("EXPORT", f"permission denied writing {path}")
        return None
    except OSError as exc:
        log_error("EXPORT", f"{type(exc).__name__}: {exc}")
        return None
    return path


def _pick(record, aliases):
    for key in aliases:
        if key in record and record[key] is not None:
            return record[key]
    return None


def _describe_load_error(exc):
    if isinstance(exc, FileNotFoundError):
        return "File not found."
    if isinstance(exc, PermissionError):
        return "Permission denied while reading the file."
    if isinstance(exc, json.JSONDecodeError):
        return "The JSON file is malformed."
    if isinstance(exc, UnicodeDecodeError):
        return "The file encoding is not UTF-8."
    if isinstance(exc, csv.Error):
        return "The CSV file is malformed."
    return str(exc) or "The file could not be read."


class DataIOService:
    """Export users (CSV) and books (JSON/CSV); import books and users (JSON/CSV)."""

    # ----- export ----------------------------------------------------------
    def export_users_csv(self, path=None):
        """Export user data (password hashes are excluded). Returns the path or None."""
        buffer = io.StringIO()
        writer = csv.DictWriter(buffer, fieldnames=USER_EXPORT_FIELDS, extrasaction="ignore")
        writer.writeheader()
        for user in user_service.get_all_users():
            writer.writerow(user)
        target = _write_text(path or _default_path("users", "csv"), buffer.getvalue())
        if target:
            log_operation("EXPORT_USERS", _operator(), target)
        return target

    def _book_records(self):
        return [
            {
                "book_name": row["BookName"],
                "book_id": row["BookId"],
                "auth": row["Auth"],
                "category": row["Category"],
                "publisher": row["Publisher"],
                "publish_time": row["PublishTime"],
                "num_storage": row["NumStorage"],
            }
            for row in book_service.get_all_books()
        ]

    def export_books_json(self, path=None):
        content = json.dumps(self._book_records(), indent=2, ensure_ascii=False)
        target = _write_text(path or _default_path("books", "json"), content)
        if target:
            log_operation("EXPORT_BOOKS", _operator(), target)
        return target

    def export_books_csv(self, path=None):
        buffer = io.StringIO()
        writer = csv.DictWriter(buffer, fieldnames=BOOK_EXPORT_FIELDS)
        writer.writeheader()
        for record in self._book_records():
            writer.writerow(record)
        target = _write_text(path or _default_path("books", "csv"), buffer.getvalue())
        if target:
            log_operation("EXPORT_BOOKS", _operator(), target)
        return target

    # ----- import ----------------------------------------------------------
    def _load_records(self, path):
        extension = os.path.splitext(path)[1].lower()
        if extension == ".json":
            with open(path, encoding="utf-8") as handle:
                data = json.load(handle)
            if isinstance(data, dict):
                data = data.get("books") or data.get("users") or data.get("records") or []
            if not isinstance(data, list):
                raise ValueError("JSON must contain a list of records.")
            return [
                {str(key).strip(): value for key, value in record.items()}
                for record in data if isinstance(record, dict)
            ]
        if extension == ".csv":
            with open(path, encoding="utf-8-sig", newline="") as handle:
                reader = csv.DictReader(handle)
                return [
                    {str(key).strip(): value for key, value in record.items() if key is not None}
                    for record in reader
                ]
        raise ValueError("Unsupported file format: use .json or .csv.")

    def import_books(self, path):
        """Import books from a JSON or CSV file. Returns (success, message)."""
        path = clean_text(path)
        try:
            records = self._load_records(path)
        except (OSError, ValueError, json.JSONDecodeError, UnicodeDecodeError, csv.Error) as exc:
            log_error("IMPORT_BOOKS", f"{type(exc).__name__}: {exc}")
            return False, _describe_load_error(exc)
        imported, errors = 0, []
        for index, record in enumerate(records, start=1):
            ok, message = book_service.add_book(
                book_name=_pick(record, BOOK_ALIASES["book_name"]),
                book_id=_pick(record, BOOK_ALIASES["book_id"]),
                auth=_pick(record, BOOK_ALIASES["auth"]),
                category=_pick(record, BOOK_ALIASES["category"]),
                publisher=_pick(record, BOOK_ALIASES["publisher"]),
                publish_time=_pick(record, BOOK_ALIASES["publish_time"]),
                num_storage=_pick(record, BOOK_ALIASES["num_storage"]),
            )
            if ok:
                imported += 1
            else:
                errors.append(f"record {index}: {message}")
        log_operation("IMPORT_BOOKS", _operator(), f"path={path}, imported={imported}")
        summary = f"Imported {imported} book(s); {len(errors)} record(s) failed."
        if errors:
            summary += " First errors: " + " | ".join(errors[:3])
        return True, summary

    def import_users(self, path):
        """Import users from a JSON or CSV file. Returns (success, message)."""
        path = clean_text(path)
        try:
            records = self._load_records(path)
        except (OSError, ValueError, json.JSONDecodeError, UnicodeDecodeError, csv.Error) as exc:
            log_error("IMPORT_USERS", f"{type(exc).__name__}: {exc}")
            return False, _describe_load_error(exc)
        imported, errors = 0, []
        for index, record in enumerate(records, start=1):
            ok, message = user_service.register_user(
                _pick(record, USER_ALIASES["student_id"]) or "",
                _pick(record, USER_ALIASES["name"]) or "",
                _pick(record, USER_ALIASES["password"]) or "",
                _pick(record, USER_ALIASES["tel"]),
            )
            if ok:
                imported += 1
            else:
                errors.append(f"record {index}: {message}")
        log_operation("IMPORT_USERS", _operator(), f"path={path}, imported={imported}")
        summary = f"Imported {imported} user(s); {len(errors)} record(s) failed."
        if errors:
            summary += " First errors: " + " | ".join(errors[:3])
        return True, summary


data_io_service = DataIOService()
