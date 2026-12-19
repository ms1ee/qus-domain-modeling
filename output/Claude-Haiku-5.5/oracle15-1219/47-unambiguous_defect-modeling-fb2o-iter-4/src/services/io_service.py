"""Data import and export in JSON and CSV formats."""
import csv
import datetime
import json
import os
import re

from config.settings import FILE_PATHS
from services.auth_service import auth_service
from services.book_service import book_service
from services.user_service import user_service
from utils.logger import log_error, log_operation

KEY_MAP = {
    "studentid": "student_id",
    "name": "name",
    "password": "password",
    "tel": "tel",
    "contact": "tel",
    "isadmin": "is_admin",
    "bookname": "book_name",
    "title": "book_name",
    "bookid": "book_id",
    "auth": "auth",
    "author": "auth",
    "category": "category",
    "publisher": "publisher",
    "publishtime": "publish_time",
    "numstorage": "num_storage",
    "stock": "num_storage",
    "quantity": "num_storage",
}

USER_EXPORT_FIELDS = ["StudentId", "Name", "IsAdmin", "tel", "CreateTime", "UpdateTime"]


def _export_target(name, extension, file_path=None):
    if file_path:
        target = file_path
    else:
        stamp = datetime.datetime.now().strftime("%Y%m%d_%H%M%S")
        target = os.path.join(FILE_PATHS["export_dir"], f"{name}_{stamp}.{extension}")
    try:
        os.makedirs(os.path.dirname(os.path.abspath(target)), exist_ok=True)
    except OSError as exc:
        log_error("export", str(exc))
        return None
    return target


def _normalize_record(raw):
    result = {}
    for key, value in raw.items():
        if key is None:
            continue
        mapped = KEY_MAP.get(re.sub(r"[\s_\-]", "", str(key)).lower())
        if mapped is None:
            continue
        text = "" if value is None else str(value).strip()
        if mapped == "publish_time" and len(text) > 10:
            text = text[:10]
        result[mapped] = text
    return result


def _to_int(text):
    if text in (None, ""):
        return 0
    return int(float(text))


def _load_records(file_path):
    """Return (records, error). Handles FileNotFoundError, PermissionError and format errors."""
    if not file_path:
        return None, "No file path was provided."
    extension = os.path.splitext(file_path)[1].lower()
    if extension not in (".json", ".csv"):
        return None, "Unsupported file type. Please use a .json or .csv file."
    try:
        with open(file_path, "r", encoding="utf-8-sig", newline="") as handle:
            if extension == ".json":
                data = json.load(handle)
                if isinstance(data, dict):
                    lists = [value for value in data.values() if isinstance(value, list)]
                    data = lists[0] if lists else [data]
                if not isinstance(data, list):
                    return None, "The JSON file must contain a list of records."
                records = [item for item in data if isinstance(item, dict)]
            else:
                records = list(csv.DictReader(handle))
    except FileNotFoundError:
        return None, f"File not found: {file_path}"
    except PermissionError:
        return None, f"Permission denied when reading: {file_path}"
    except (OSError, ValueError) as exc:
        log_error("import_load", str(exc))
        return None, f"Cannot read the file: {exc}"
    return records, None


def _summary(label, added, rejected):
    message = f"{label} finished: {added} added, {len(rejected)} rejected."
    if rejected:
        message += "\n  " + "\n  ".join(rejected[:10])
    return message


class IOService:
    """Exports user/book data and imports records from JSON or CSV files."""

    def export_users_csv(self, file_path=None):
        """Export user data (without password hashes) as CSV. Returns the path or None."""
        target = _export_target("users", "csv", file_path)
        if target is None:
            return None
        rows = user_service.get_all_users()
        try:
            with open(target, "w", encoding="utf-8", newline="") as handle:
                writer = csv.DictWriter(handle, fieldnames=USER_EXPORT_FIELDS, extrasaction="ignore")
                writer.writeheader()
                writer.writerows(rows)
        except OSError as exc:
            log_error("export_users", str(exc))
            return None
        log_operation("export_users", auth_service.current_user, f"path={target}; count={len(rows)}")
        return target

    def export_books_json(self, file_path=None):
        """Export book data as JSON. Returns the path or None."""
        target = _export_target("books", "json", file_path)
        if target is None:
            return None
        rows = book_service.get_all_books()
        try:
            with open(target, "w", encoding="utf-8") as handle:
                json.dump(rows, handle, ensure_ascii=False, indent=2, default=str)
        except (OSError, TypeError, ValueError) as exc:
            log_error("export_books", str(exc))
            return None
        log_operation("export_books", auth_service.current_user, f"path={target}; count={len(rows)}")
        return target

    def import_books(self, file_path):
        """Import books from a JSON or CSV file. Returns (bool success, str message)."""
        records, error = _load_records(file_path)
        if error:
            return False, error
        added, rejected = 0, []
        for index, raw in enumerate(records, start=1):
            data = _normalize_record(raw)
            try:
                stock = _to_int(data.get("num_storage", ""))
            except ValueError:
                rejected.append(f"record {index}: stock quantity is not a number")
                continue
            ok, message = book_service.add_book(
                book_name=data.get("book_name", ""),
                book_id=data.get("book_id", ""),
                auth=data.get("auth", ""),
                category=data.get("category") or None,
                publisher=data.get("publisher") or None,
                publish_time=data.get("publish_time") or None,
                num_storage=stock,
            )
            if ok:
                added += 1
            else:
                rejected.append(f"record {index}: {message}")
        log_operation("import_books", auth_service.current_user, f"path={file_path}; added={added}")
        return True, _summary("Book import", added, rejected)

    def import_users(self, file_path):
        """Import users from a JSON or CSV file. Passwords are hashed on storage. Returns (bool, str)."""
        records, error = _load_records(file_path)
        if error:
            return False, error
        added, rejected = 0, []
        for index, raw in enumerate(records, start=1):
            data = _normalize_record(raw)
            ok, message = user_service.register_user(
                data.get("student_id", ""),
                data.get("name", ""),
                data.get("password", ""),
                data.get("tel") or None,
            )
            if not ok:
                rejected.append(f"record {index}: {message}")
                continue
            added += 1
            if data.get("is_admin", "").lower() in ("1", "true", "yes", "y"):
                user_service.set_admin(data.get("student_id"), True)
        log_operation("import_users", auth_service.current_user, f"path={file_path}; added={added}")
        return True, _summary("User import", added, rejected)


io_service = IOService()
