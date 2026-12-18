"""Import and export of user and book data (JSON and CSV)."""
import csv
import json
import os
from datetime import datetime

from config.settings import FILE_PATHS, ensure_directories
from services.auth_service import auth_service
from services.book_service import book_service
from services.user_service import user_service
from utils.errors import DatabaseError
from utils.logger import log_error, log_operation
from utils.validators import clean_text, validator

USER_EXPORT_FIELDS = ["StudentId", "Name", "Password", "IsAdmin", "tel", "CreateTime"]
BOOK_EXPORT_FIELDS = ["BookName", "BookId", "Auth", "Category", "Publisher", "PublishTime",
                      "NumStorage", "NumCanBorrow", "NumBookinged"]


def _pick(record, *keys):
    """Return the first non-None value among the given keys."""
    for key in keys:
        if key in record and record[key] is not None:
            return record[key]
    return None


def _to_flag(value):
    return str(value).strip().lower() in ("1", "true", "yes", "y", "admin")


def _read_records(file_path):
    """Read a JSON or CSV file. Returns (records, error_message)."""
    path = clean_text(file_path)
    if not path:
        return None, "No file path was given."
    if not os.path.isfile(path):
        return None, f"File not found: {path}"
    ext = os.path.splitext(path)[1].lower()
    try:
        with open(path, "r", encoding="utf-8-sig", newline="") as handle:
            if ext == ".json":
                data = json.load(handle)
                if isinstance(data, dict):
                    for key in ("records", "data", "users", "books"):
                        if isinstance(data.get(key), list):
                            data = data[key]
                            break
                if not isinstance(data, list):
                    return None, "The JSON file must contain a list of records."
            elif ext == ".csv":
                data = list(csv.DictReader(handle))
            else:
                return None, "Unsupported file type. Use a .json or .csv file."
    except PermissionError:
        return None, "Permission denied when reading the file."
    except json.JSONDecodeError:
        return None, "The JSON file is malformed."
    except UnicodeDecodeError:
        return None, "The file encoding is not supported. Use UTF-8."
    except (OSError, csv.Error) as exc:
        log_error("IMPORT", f"could not read {path}: {exc}")
        return None, f"Could not read the file: {exc}"
    records = [record for record in data if isinstance(record, dict)]
    if not records:
        return None, "The file contains no valid records."
    return records, ""


class DataService:
    @staticmethod
    def _default_path(name, fmt):
        ensure_directories()
        stamp = datetime.now().strftime("%Y%m%d_%H%M%S")
        return os.path.join(FILE_PATHS["export_dir"], f"{name}_{stamp}.{fmt}")

    def _export(self, loader, fields, name, fmt, path):
        fmt = (fmt or "").lower()
        if fmt not in ("csv", "json"):
            log_error("EXPORT", f"unsupported format: {fmt}")
            return None
        try:
            records = loader()
        except DatabaseError as exc:
            log_error("EXPORT", str(exc))
            return None
        rows = [{field: record.get(field) for field in fields} for record in records]
        target = path or self._default_path(name, fmt)
        try:
            ensure_directories()
            with open(target, "w", encoding="utf-8", newline="") as handle:
                if fmt == "csv":
                    writer = csv.DictWriter(handle, fieldnames=fields)
                    writer.writeheader()
                    writer.writerows(rows)
                else:
                    json.dump(rows, handle, ensure_ascii=False, indent=2, default=str)
        except (OSError, csv.Error, TypeError, ValueError) as exc:
            log_error("EXPORT", f"failed to write {target}: {exc}")
            return None
        log_operation("EXPORT", auth_service.current_actor(),
                      f"exported {len(rows)} {name} record(s) to {target}")
        return target

    def export_users(self, fmt="csv", path=None):
        """Export user data. Returns the file path, or None on failure."""
        return self._export(user_service.get_all_users, USER_EXPORT_FIELDS, "users", fmt, path)

    def export_books(self, fmt="json", path=None):
        """Export book data. Returns the file path, or None on failure."""
        return self._export(book_service.get_all_books, BOOK_EXPORT_FIELDS, "books", fmt, path)

    def import_books(self, file_path):
        """Import books from a JSON or CSV file. Returns (success, message)."""
        records, error = _read_records(file_path)
        if records is None:
            return False, error
        added = 0
        failures = []
        for index, record in enumerate(records, start=1):
            stock = _pick(record, "NumStorage", "num_storage", "stock")
            ok, message = book_service.add_book(
                book_name=_pick(record, "BookName", "book_name", "title") or "",
                book_id=_pick(record, "BookId", "book_id") or "",
                auth=_pick(record, "Auth", "author") or "",
                category=_pick(record, "Category", "category") or None,
                publisher=_pick(record, "Publisher", "publisher") or None,
                publish_time=_pick(record, "PublishTime", "publish_time") or None,
                num_storage=stock if stock not in (None, "") else 0,
            )
            if ok:
                added += 1
            else:
                failures.append(f"record {index}: {message}")
        log_operation("IMPORT_BOOKS", auth_service.current_actor(),
                      f"{added} added, {len(failures)} failed from {file_path}")
        summary = f"Import finished: {added} book(s) added, {len(failures)} failed."
        if failures:
            summary += " First problems: " + " | ".join(failures[:5])
        return added > 0 or not failures, summary

    def import_users(self, file_path):
        """Import users from a JSON or CSV file. Returns (success, message)."""
        records, error = _read_records(file_path)
        if records is None:
            return False, error
        added = 0
        failures = []
        for index, record in enumerate(records, start=1):
            raw_password = _pick(record, "Password", "password")
            password = "" if raw_password is None else str(raw_password)
            ok, message = user_service.create_user(
                student_id=_pick(record, "StudentId", "student_id", "sid") or "",
                name=_pick(record, "Name", "name") or "",
                password=password,
                tel=_pick(record, "tel", "Tel", "contact") or None,
                is_admin=1 if _to_flag(_pick(record, "IsAdmin", "is_admin") or "0") else 0,
                password_is_hash=validator.is_md5_hash(password),
            )
            if ok:
                added += 1
            else:
                failures.append(f"record {index}: {message}")
        log_operation("IMPORT_USERS", auth_service.current_actor(),
                      f"{added} added, {len(failures)} failed from {file_path}")
        summary = f"Import finished: {added} user(s) added, {len(failures)} failed."
        if failures:
            summary += " First problems: " + " | ".join(failures[:5])
        return added > 0 or not failures, summary


data_service = DataService()
