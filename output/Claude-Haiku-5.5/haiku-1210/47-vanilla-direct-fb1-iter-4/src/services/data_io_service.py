"""Data import and export in JSON and CSV formats."""
import csv
import datetime
import json
import os
import re

from config import settings
from services.book_service import book_service
from services.operator import current_operator
from services.user_service import user_service
from utils.logger import log_error, log_operation

USER_EXPORT_FIELDS = ["StudentId", "Name", "IsAdmin", "tel", "CreateTime"]


def _stamp():
    return datetime.datetime.now().strftime("%Y%m%d_%H%M%S")


def _target_path(prefix, extension, path=None):
    if path:
        return path
    return os.path.join(settings.FILE_PATHS["export_dir"], f"{prefix}_{_stamp()}.{extension}")


def _text(value):
    return "" if value is None else str(value).strip()


def _normalize(record):
    return {
        re.sub(r"[\s_]", "", str(key)).lower(): (value.strip() if isinstance(value, str) else value)
        for key, value in record.items() if key is not None
    }


def _read_records(path):
    extension = os.path.splitext(path)[1].lower()
    if extension == ".json":
        with open(path, "r", encoding="utf-8-sig") as handle:
            data = json.load(handle)
        if isinstance(data, dict):
            for key in ("users", "books", "records", "data"):
                if isinstance(data.get(key), list):
                    data = data[key]
                    break
            else:
                raise ValueError("JSON object must contain a list of records.")
        if not isinstance(data, list):
            raise ValueError("JSON must contain a list of records.")
        return [_normalize(item) for item in data if isinstance(item, dict)]
    if extension == ".csv":
        with open(path, "r", newline="", encoding="utf-8-sig") as handle:
            return [_normalize(row) for row in csv.DictReader(handle)]
    raise ValueError("Unsupported file type. Use a .json or .csv file.")


def _safe_read(path):
    try:
        return _read_records(path), None
    except FileNotFoundError:
        return None, "File not found."
    except PermissionError:
        return None, "Permission denied while reading the file."
    except (ValueError, csv.Error) as exc:
        return None, f"Invalid file content: {exc}"
    except OSError as exc:
        log_error("file read", str(exc))
        return None, f"Could not read the file: {exc}"


def export_users_csv(path=None):
    """Export user data (without password hashes) as CSV. Returns the path or None."""
    try:
        target = _target_path("users", "csv", path)
        os.makedirs(os.path.dirname(os.path.abspath(target)), exist_ok=True)
        users = user_service.get_all_users()
        with open(target, "w", newline="", encoding="utf-8") as handle:
            writer = csv.DictWriter(handle, fieldnames=USER_EXPORT_FIELDS, extrasaction="ignore")
            writer.writeheader()
            for user in users:
                writer.writerow(user)
        log_operation("data export", current_operator(), f"users -> {target}")
        return target
    except (OSError, csv.Error) as exc:
        log_error("export users", str(exc))
        return None


def export_books_json(path=None):
    """Export book data as JSON. Returns the path or None."""
    try:
        target = _target_path("books", "json", path)
        os.makedirs(os.path.dirname(os.path.abspath(target)), exist_ok=True)
        books = book_service.get_all_books()
        with open(target, "w", encoding="utf-8") as handle:
            json.dump(books, handle, ensure_ascii=False, indent=2, default=str)
        log_operation("data export", current_operator(), f"books -> {target}")
        return target
    except (OSError, TypeError, ValueError) as exc:
        log_error("export books", str(exc))
        return None


def import_users(path):
    """Import users from a JSON or CSV file. Returns (success, message)."""
    records, error = _safe_read(path)
    if error:
        return False, error
    created = skipped = 0
    for record in records:
        student_id = _text(record.get("studentid"))
        name = _text(record.get("name"))
        password = _text(record.get("password")) if record.get("password") is not None else ""
        tel = _text(record.get("tel") or record.get("contact")) or None
        is_admin = _text(record.get("isadmin")).lower() in ("1", "true", "yes", "y", "admin")
        if not student_id or not name or not password:
            skipped += 1
            continue
        ok, _ = user_service.create_user(student_id, name, password, tel, is_admin)
        if ok:
            created += 1
        else:
            skipped += 1
    log_operation("data import", current_operator(), f"users from {path}: {created} created, {skipped} skipped")
    return True, f"Import finished: {created} user(s) imported, {skipped} record(s) skipped."


def import_books(path):
    """Import books from a JSON or CSV file. Returns (success, message)."""
    records, error = _safe_read(path)
    if error:
        return False, error
    created = skipped = 0
    problems = []
    for record in records:
        title = _text(record.get("bookname") or record.get("title"))
        book_id = _text(record.get("bookid") or record.get("id"))
        author = _text(record.get("auth") or record.get("author"))
        category = _text(record.get("category")) or None
        publisher = _text(record.get("publisher")) or None
        publish_time = _text(record.get("publishtime") or record.get("publishdate")) or None
        stock = _text(record.get("numstorage") or record.get("stock")) or "0"
        ok, message = book_service.add_book(title, book_id, author, category, publisher,
                                            publish_time, stock)
        if ok:
            created += 1
        else:
            skipped += 1
            if len(problems) < 5:
                problems.append(f"{book_id or '(no ID)'}: {message}")
    log_operation("data import", current_operator(), f"books from {path}: {created} created, {skipped} skipped")
    summary = f"Import finished: {created} book(s) imported, {skipped} record(s) skipped."
    if problems:
        summary += "\nExamples of skipped records:\n  " + "\n  ".join(problems)
    return True, summary
