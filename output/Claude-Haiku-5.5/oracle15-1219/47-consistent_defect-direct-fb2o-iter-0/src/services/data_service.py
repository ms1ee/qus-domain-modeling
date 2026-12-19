"""Import and export of user and book data in JSON and CSV formats."""
import csv
import json
import os
from datetime import datetime

from config.settings import FILE_PATHS
from services.auth_service import auth_service
from services.book_service import book_service
from services.user_service import user_service
from utils.database import db_manager
from utils.logger import log_error, log_operation

BOOK_EXPORT_FIELDS = ["BookName", "BookId", "Auth", "Category", "Publisher", "PublishTime",
                      "NumStorage", "NumCanBorrow", "NumBookinged"]
USER_EXPORT_FIELDS = ["StudentId", "Name", "IsAdmin", "tel", "CreateTime"]

BOOK_IMPORT_ALIASES = {
    "bookname": "BookName", "title": "BookName", "bookid": "BookId", "id": "BookId",
    "auth": "Auth", "author": "Auth", "category": "Category", "publisher": "Publisher",
    "publishtime": "PublishTime", "publishdate": "PublishTime", "numstorage": "NumStorage",
    "stock": "NumStorage", "quantity": "NumStorage",
}
USER_IMPORT_ALIASES = {
    "studentid": "StudentId", "id": "StudentId", "name": "Name", "password": "Password",
    "tel": "tel", "contact": "tel", "isadmin": "IsAdmin", "admin": "IsAdmin",
}


def _normalize(record, aliases):
    result = {}
    for key, value in record.items():
        if key is None:
            continue
        canonical = aliases.get(str(key).strip().lower().replace("_", "").replace(" ", ""))
        if canonical:
            result[canonical] = value
    return result


def _text(value):
    return "" if value is None else str(value).strip()


def _to_bool(value):
    return _text(value).lower() in ("1", "true", "yes", "y")


def _read_records(file_path):
    """Read JSON (list of objects) or CSV (header row) records. Raises on failure."""
    lower = file_path.lower()
    with open(file_path, "r", encoding="utf-8-sig", newline="") as handle:
        if lower.endswith(".json"):
            data = json.load(handle)
            if isinstance(data, dict):
                data = next((value for value in data.values() if isinstance(value, list)), [])
            if not isinstance(data, list):
                raise ValueError("JSON must contain a list of records.")
            return [record for record in data if isinstance(record, dict)]
        if lower.endswith(".csv"):
            return list(csv.DictReader(handle))
    raise ValueError("Unsupported file type. Use a .json or .csv file.")


def _project(rows, fields):
    return [{field: row.get(field) for field in fields} for row in rows]


def _default_path(name, extension):
    stamp = datetime.now().strftime("%Y%m%d_%H%M%S")
    return os.path.join(FILE_PATHS["data_dir"], f"{name}_export_{stamp}.{extension}")


def _write_csv(path, rows, fields):
    with open(path, "w", newline="", encoding="utf-8") as handle:
        writer = csv.DictWriter(handle, fieldnames=fields, extrasaction="ignore")
        writer.writeheader()
        writer.writerows(rows)


def _write_json(path, rows):
    with open(path, "w", encoding="utf-8") as handle:
        json.dump(rows, handle, ensure_ascii=False, indent=2, default=str)


def _add_book_record(record):
    return book_service.add_book(
        book_name=_text(record.get("BookName")),
        book_id=_text(record.get("BookId")),
        auth=_text(record.get("Auth")),
        category=_text(record.get("Category")) or None,
        publisher=_text(record.get("Publisher")) or None,
        publish_time=_text(record.get("PublishTime")) or None,
        num_storage=_text(record.get("NumStorage")) or 0,
    )


def _add_user_record(record):
    return user_service.create_user(
        _text(record.get("StudentId")),
        _text(record.get("Name")),
        _text(record.get("Password")),
        _text(record.get("tel")) or None,
        _to_bool(record.get("IsAdmin")),
    )


class DataService:
    """Import/export operations. Exports return the file path or None; imports return (bool, str)."""

    def _export(self, file_path, default_name, extension, writer, rows):
        path = file_path or _default_path(default_name, extension)
        try:
            os.makedirs(os.path.dirname(os.path.abspath(path)), exist_ok=True)
            writer(path, rows)
        except (OSError, TypeError, ValueError) as exc:
            log_error("export", f"{path}: {exc}")
            return None
        log_operation("export", auth_service.current_actor_id(), f"{default_name} exported to {path}")
        return path

    def export_users_csv(self, file_path=None):
        rows = user_service.get_all_users()
        return self._export(file_path, "users", "csv",
                            lambda p, r: _write_csv(p, r, USER_EXPORT_FIELDS), rows)

    def export_users_json(self, file_path=None):
        rows = _project(user_service.get_all_users(), USER_EXPORT_FIELDS)
        return self._export(file_path, "users", "json", _write_json, rows)

    def export_books_json(self, file_path=None):
        rows = _project(db_manager.execute_query("SELECT * FROM book ORDER BY BookId"), BOOK_EXPORT_FIELDS)
        return self._export(file_path, "books", "json", _write_json, rows)

    def export_books_csv(self, file_path=None):
        rows = db_manager.execute_query("SELECT * FROM book ORDER BY BookId")
        return self._export(file_path, "books", "csv",
                            lambda p, r: _write_csv(p, r, BOOK_EXPORT_FIELDS), rows)

    def _import(self, file_path, aliases, handler, label):
        if not file_path:
            return False, "No file path given."
        try:
            records = _read_records(file_path)
        except FileNotFoundError:
            return False, f"File not found: {file_path}"
        except PermissionError:
            return False, f"Permission denied while reading: {file_path}"
        except (OSError, ValueError, csv.Error, UnicodeDecodeError) as exc:
            log_error("import", f"{file_path}: {exc}")
            return False, f"Could not read the file: {exc}"
        if not records:
            return False, "The file contains no records."
        added = 0
        errors = []
        for index, raw in enumerate(records, start=1):
            ok, message = handler(_normalize(raw, aliases))
            if ok:
                added += 1
            else:
                errors.append(f"record {index}: {message}")
        log_operation("import", auth_service.current_actor_id(),
                      f"{label}: {added} added, {len(errors)} failed from {file_path}")
        summary = f"Import finished: {added} {label} added, {len(errors)} failed."
        if errors:
            summary += "\n  " + "\n  ".join(errors[:5])
            if len(errors) > 5:
                summary += "\n  ..."
        return added > 0, summary

    def import_books(self, file_path):
        return self._import(file_path, BOOK_IMPORT_ALIASES, _add_book_record, "book(s)")

    def import_users(self, file_path):
        return self._import(file_path, USER_IMPORT_ALIASES, _add_user_record, "user(s)")


data_service = DataService()
