"""Import and export of user and book data in JSON and CSV formats."""
import csv
import json
import os
from datetime import datetime

from config.settings import FILE_PATHS
from services.auth_service import auth_service
from services.book_service import book_service
from services.user_service import user_service
from utils.database import DatabaseError
from utils.logger import log_error, log_operation

BOOK_EXPORT_FIELDS = [
    "BookName", "BookId", "Auth", "Category", "Publisher",
    "PublishTime", "NumStorage", "NumCanBorrow", "NumBookinged",
]
# Passwords are intentionally not exported.
USER_EXPORT_FIELDS = ["StudentId", "Name", "IsAdmin", "tel", "CreateTime", "UpdateTime"]

_KEY_ALIASES = {
    "studentid": "StudentId", "id": "StudentId", "sid": "StudentId",
    "name": "Name", "username": "Name",
    "password": "Password", "pwd": "Password",
    "tel": "tel", "contact": "tel", "phone": "tel", "email": "tel",
    "isadmin": "IsAdmin", "admin": "IsAdmin", "role": "IsAdmin",
    "bookname": "BookName", "title": "BookName",
    "bookid": "BookId", "isbn": "BookId",
    "auth": "Auth", "author": "Auth",
    "category": "Category",
    "publisher": "Publisher",
    "publishtime": "PublishTime", "publishdate": "PublishTime", "publishtime_": "PublishTime",
    "numstorage": "NumStorage", "stock": "NumStorage", "quantity": "NumStorage",
}


def _actor():
    user = auth_service.current_user
    return user["StudentId"] if user else "system"


def default_export_path(name, extension):
    stamp = datetime.now().strftime("%Y%m%d_%H%M%S")
    return os.path.join(FILE_PATHS["export_dir"], f"{name}_{stamp}.{extension}")


def _normalise_key(key):
    return str(key).strip().lower().replace("_", "").replace(" ", "")


def _normalise_record(raw):
    record = {}
    for key, value in raw.items():
        canonical = _KEY_ALIASES.get(_normalise_key(key))
        if canonical:
            record[canonical] = "" if value is None else str(value).strip()
    return record


def read_records(path):
    """Read records from a JSON (list of objects) or CSV file.

    Raises FileNotFoundError, PermissionError, ValueError or csv.Error on failure.
    """
    extension = os.path.splitext(path)[1].lower()
    if extension == ".json":
        with open(path, "r", encoding="utf-8") as handle:
            data = json.load(handle)
        if isinstance(data, dict):
            for key in ("records", "data", "users", "books"):
                if isinstance(data.get(key), list):
                    data = data[key]
                    break
        if not isinstance(data, list):
            raise ValueError("JSON file must contain a list of records.")
        return [_normalise_record(item) for item in data if isinstance(item, dict)]
    if extension == ".csv":
        with open(path, "r", encoding="utf-8-sig", newline="") as handle:
            reader = csv.DictReader(handle)
            return [_normalise_record(row) for row in reader]
    raise ValueError("Unsupported file type. Use a .json or .csv file.")


def _ensure_parent(path):
    parent = os.path.dirname(os.path.abspath(path))
    os.makedirs(parent, exist_ok=True)


def export_users_csv(path=None):
    """Export user data (without passwords) as CSV. Returns (bool, message)."""
    target = path or default_export_path("users", "csv")
    try:
        users = user_service.get_all_users()
        _ensure_parent(target)
        with open(target, "w", encoding="utf-8", newline="") as handle:
            writer = csv.DictWriter(handle, fieldnames=USER_EXPORT_FIELDS, extrasaction="ignore")
            writer.writeheader()
            for user in users:
                writer.writerow(user)
    except (OSError, csv.Error, DatabaseError) as exc:
        log_error("export_users_csv", str(exc))
        return False, "Export failed: could not write the target file."
    log_operation("EXPORT_USERS", _actor(), f"exported {len(users)} users to {target}")
    return True, f"Exported {len(users)} user(s) to {target}."


def export_books_json(path=None):
    """Export book data as JSON. Returns (bool, message)."""
    target = path or default_export_path("books", "json")
    try:
        books = book_service.get_all_books()
        payload = [{field: book.get(field) for field in BOOK_EXPORT_FIELDS} for book in books]
        _ensure_parent(target)
        with open(target, "w", encoding="utf-8") as handle:
            json.dump(payload, handle, ensure_ascii=False, indent=2)
    except (OSError, TypeError, ValueError, DatabaseError) as exc:
        log_error("export_books_json", str(exc))
        return False, "Export failed: could not write the target file."
    log_operation("EXPORT_BOOKS", _actor(), f"exported {len(payload)} books to {target}")
    return True, f"Exported {len(payload)} book(s) to {target}."


def import_books(path):
    """Import books from a JSON or CSV file. Returns (bool, message)."""
    try:
        records = read_records(path)
    except FileNotFoundError:
        return False, f"File not found: {path}"
    except PermissionError:
        return False, f"Permission denied reading: {path}"
    except (OSError, ValueError, csv.Error) as exc:
        log_error("import_books", str(exc))
        return False, f"Could not read the file: {exc}"

    added, errors = 0, []
    for index, record in enumerate(records, start=1):
        try:
            stock = int(record.get("NumStorage") or 0)
        except ValueError:
            errors.append(f"row {index}: stock quantity is not a number")
            continue
        ok, message = book_service.add_book(
            record.get("BookName", ""),
            record.get("BookId", ""),
            record.get("Auth", ""),
            record.get("Category") or None,
            record.get("Publisher") or None,
            record.get("PublishTime") or None,
            stock,
        )
        if ok:
            added += 1
        else:
            errors.append(f"row {index} ({record.get('BookId', '?')}): {message}")
    summary = f"Import finished: {added} book(s) added, {len(errors)} rejected."
    log_operation("IMPORT_BOOKS", _actor(), f"{summary} source={path}")
    return True, _with_details(summary, errors)


def import_users(path):
    """Import users from a JSON or CSV file. Returns (bool, message)."""
    try:
        records = read_records(path)
    except FileNotFoundError:
        return False, f"File not found: {path}"
    except PermissionError:
        return False, f"Permission denied reading: {path}"
    except (OSError, ValueError, csv.Error) as exc:
        log_error("import_users", str(exc))
        return False, f"Could not read the file: {exc}"

    added, errors = 0, []
    for index, record in enumerate(records, start=1):
        sid = record.get("StudentId", "")
        ok, message = user_service.register_user(
            sid, record.get("Name", ""), record.get("Password", ""), record.get("tel") or None
        )
        if not ok:
            errors.append(f"row {index} ({sid or '?'}): {message}")
            continue
        added += 1
        if record.get("IsAdmin", "").lower() in ("1", "true", "yes", "y"):
            user_service.set_user_role(sid, True)
    summary = f"Import finished: {added} user(s) added, {len(errors)} rejected."
    log_operation("IMPORT_USERS", _actor(), f"{summary} source={path}")
    return True, _with_details(summary, errors)


def _with_details(summary, errors):
    if not errors:
        return summary
    shown = "\n  ".join(errors[:5])
    more = f"\n  ... and {len(errors) - 5} more" if len(errors) > 5 else ""
    return f"{summary}\n  {shown}{more}"
