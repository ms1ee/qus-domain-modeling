"""Import and export of user and book data in CSV and JSON formats."""
import csv
import json
import os
from datetime import datetime

from config.settings import DEFAULT_IMPORT_PASSWORD, FILE_PATHS
from services.auth_service import auth_service
from services.book_service import book_service
from services.user_service import user_service
from utils.database import db_manager
from utils.logger import log_error, log_operation

USER_EXPORT_FIELDS = ["StudentId", "Name", "IsAdmin", "tel", "CreateTime"]


def _actor():
    return auth_service.current_user_id


def _export_path(prefix, extension, path):
    if path:
        return path
    os.makedirs(FILE_PATHS["export_dir"], exist_ok=True)
    stamp = datetime.now().strftime("%Y%m%d_%H%M%S")
    return os.path.join(FILE_PATHS["export_dir"], f"{prefix}_{stamp}.{extension}")


def export_users_csv(path=None):
    """Export user data (without password hashes) as CSV. Returns the file path or None."""
    try:
        rows = db_manager.execute_query(
            "SELECT StudentId, Name, IsAdmin, tel, CreateTime FROM user ORDER BY StudentId"
        )
        target = _export_path("users", "csv", path)
        with open(target, "w", newline="", encoding="utf-8-sig") as handle:
            writer = csv.DictWriter(handle, fieldnames=USER_EXPORT_FIELDS, extrasaction="ignore")
            writer.writeheader()
            for row in rows:
                writer.writerow(row)
        log_operation("export_users", _actor(), f"Exported {len(rows)} users to {target}")
        return target
    except (OSError, csv.Error) as exc:
        log_error("export_users", str(exc))
        return None


def export_books_json(path=None):
    """Export book data as JSON. Returns the file path or None."""
    try:
        rows = db_manager.execute_query("SELECT * FROM book ORDER BY BookId")
        target = _export_path("books", "json", path)
        with open(target, "w", encoding="utf-8") as handle:
            json.dump(rows, handle, ensure_ascii=False, indent=2)
        log_operation("export_books", _actor(), f"Exported {len(rows)} books to {target}")
        return target
    except (OSError, TypeError, ValueError) as exc:
        log_error("export_books", str(exc))
        return None


def load_records(path):
    """Load records from a JSON or CSV file. Returns list of dicts with lower-case keys, or None."""
    if not path:
        return None
    extension = os.path.splitext(path)[1].lower()
    try:
        if extension == ".json":
            with open(path, "r", encoding="utf-8-sig") as handle:
                data = json.load(handle)
            if isinstance(data, dict):
                data = next((value for value in data.values() if isinstance(value, list)), None)
            if not isinstance(data, list):
                return None
            return [
                {str(key).strip().lower(): value for key, value in item.items()}
                for item in data
                if isinstance(item, dict)
            ]
        if extension == ".csv":
            with open(path, "r", newline="", encoding="utf-8-sig") as handle:
                reader = csv.DictReader(handle)
                return [
                    {
                        (key or "").strip().lower(): (value.strip() if isinstance(value, str) else "")
                        for key, value in row.items()
                    }
                    for row in reader
                ]
        log_error("import", f"Unsupported file type: {path}")
        return None
    except FileNotFoundError:
        log_error("import", f"File not found: {path}")
        return None
    except PermissionError:
        log_error("import", f"Permission denied: {path}")
        return None
    except (OSError, ValueError, csv.Error) as exc:
        log_error("import", f"Cannot parse {path}: {exc}")
        return None


def _get(record, *keys):
    for key in keys:
        value = record.get(key)
        if value is not None and str(value).strip() != "":
            return str(value).strip()
    return ""


def import_users(path):
    """Import users from JSON/CSV. Returns (imported_count, errors) or None if the file cannot be read."""
    records = load_records(path)
    if records is None:
        return None
    imported = 0
    errors = []
    for number, record in enumerate(records, start=1):
        student_id = _get(record, "studentid", "student_id", "id")
        password = _get(record, "password") or DEFAULT_IMPORT_PASSWORD
        ok, message = user_service.register_user(
            student_id, _get(record, "name"), password, _get(record, "tel", "contact") or None
        )
        if not ok:
            errors.append(f"Record {number} ({student_id or '?'}): {message}")
            continue
        if _get(record, "isadmin", "is_admin").lower() in ("1", "true", "yes"):
            user_service.set_admin_flag(student_id, True)
        imported += 1
    log_operation("import_users", _actor(), f"Imported {imported} users from {path}; {len(errors)} skipped")
    return imported, errors


def import_books(path):
    """Import books from JSON/CSV. Returns (imported_count, errors) or None if the file cannot be read."""
    records = load_records(path)
    if records is None:
        return None
    imported = 0
    errors = []
    for number, record in enumerate(records, start=1):
        book_id = _get(record, "bookid", "book_id", "isbn")
        ok, message = book_service.add_book(
            _get(record, "bookname", "title", "book_name"),
            book_id,
            _get(record, "auth", "author"),
            _get(record, "category") or None,
            _get(record, "publisher") or None,
            _get(record, "publishtime", "publish_time") or None,
            _get(record, "numstorage", "stock", "num_storage") or "0",
        )
        if not ok:
            errors.append(f"Record {number} ({book_id or '?'}): {message}")
            continue
        imported += 1
    log_operation("import_books", _actor(), f"Imported {imported} books from {path}; {len(errors)} skipped")
    return imported, errors
