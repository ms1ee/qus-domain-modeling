"""Data import and export in JSON and CSV formats."""
import csv
import json
import os
from datetime import datetime

from config.settings import FILE_PATHS
from services.auth_service import current_operator_id
from services.book_service import book_service
from services.user_service import user_service
from utils.logger import log_error, log_operation

USER_EXPORT_FIELDS = ["StudentId", "Name", "IsAdmin", "tel", "CreateTime"]
BOOK_EXPORT_FIELDS = ["BookName", "BookId", "Auth", "Category", "Publisher",
                      "PublishTime", "NumStorage", "NumCanBorrow", "NumBookinged"]
MAX_REPORTED_ERRORS = 10


def _default_path(prefix, extension):
    os.makedirs(FILE_PATHS["export_dir"], exist_ok=True)
    stamp = datetime.now().strftime("%Y%m%d_%H%M%S")
    return os.path.join(FILE_PATHS["export_dir"], f"{prefix}_{stamp}.{extension}")


def _pick(record, *keys):
    """Return the first non-empty value among the given keys."""
    for key in keys:
        if key in record and record[key] not in (None, ""):
            return record[key]
    return None


def _to_int(value, default=0):
    try:
        return int(str(value).strip())
    except (TypeError, ValueError):
        return default


def _to_bool(value):
    return str(value).strip().lower() in ("1", "true", "yes", "y", "admin")


def _read_records(file_path):
    """Read JSON or CSV records. Returns (list_of_dicts or None, error_message)."""
    extension = os.path.splitext(file_path)[1].lower()
    try:
        with open(file_path, "r", encoding="utf-8-sig", newline="") as handle:
            if extension == ".json":
                data = json.load(handle)
                if isinstance(data, dict):
                    data = data.get("users") or data.get("books") or data.get("records") or [data]
            elif extension == ".csv":
                data = list(csv.DictReader(handle))
            else:
                return None, "Unsupported file format. Use a .json or .csv file."
    except FileNotFoundError:
        log_error("IMPORT_READ", f"File not found: {file_path}")
        return None, f"File not found: {file_path}"
    except PermissionError:
        log_error("IMPORT_READ", f"Permission denied: {file_path}")
        return None, "Permission denied while reading the file."
    except (json.JSONDecodeError, csv.Error, UnicodeDecodeError, ValueError) as exc:
        log_error("IMPORT_READ", str(exc))
        return None, f"The file content is invalid: {exc}"
    except OSError as exc:
        log_error("IMPORT_READ", str(exc))
        return None, "The file could not be read."
    if not isinstance(data, list):
        return None, "The file must contain a list of records."
    return data, ""


class ImportExportService:
    """Exports user and book data and imports them from JSON or CSV files."""

    def export_users_csv(self, file_path=None):
        """Export users to CSV (passwords are never exported). Returns the path or None."""
        path = file_path or _default_path("users", "csv")
        try:
            users = user_service.get_all_users()
            with open(path, "w", encoding="utf-8", newline="") as handle:
                writer = csv.writer(handle)
                writer.writerow(USER_EXPORT_FIELDS)
                for user in users:
                    writer.writerow([user.student_id, user.name, user.is_admin,
                                     user.tel or "", user.create_time or ""])
        except (OSError, ValueError) as exc:
            log_error("EXPORT_USERS", str(exc))
            return None
        log_operation("EXPORT_USERS", current_operator_id(), f"Exported {len(users)} users to {path}")
        return path

    def export_books_json(self, file_path=None):
        """Export books to JSON. Returns the path or None."""
        path = file_path or _default_path("books", "json")
        try:
            books = book_service.get_all_books()
            records = [{
                "BookName": b.book_name, "BookId": b.book_id, "Auth": b.author,
                "Category": b.category, "Publisher": b.publisher,
                "PublishTime": b.publish_time, "NumStorage": b.num_storage,
                "NumCanBorrow": b.num_can_borrow, "NumBookinged": b.num_bookinged,
            } for b in books]
            with open(path, "w", encoding="utf-8") as handle:
                json.dump(records, handle, ensure_ascii=False, indent=2)
        except (OSError, ValueError, TypeError) as exc:
            log_error("EXPORT_BOOKS", str(exc))
            return None
        log_operation("EXPORT_BOOKS", current_operator_id(), f"Exported {len(books)} books to {path}")
        return path

    def import_users(self, file_path):
        """Import users from JSON or CSV. Passwords in the file are plain text and are hashed.
        Returns (success, message)."""
        records, error = _read_records(file_path)
        if records is None:
            return False, error
        imported, errors = 0, []
        for index, record in enumerate(records, start=1):
            if not isinstance(record, dict):
                errors.append(f"Record {index}: not an object")
                continue
            student_id = _pick(record, "StudentId", "student_id", "studentId")
            name = _pick(record, "Name", "name")
            password = _pick(record, "Password", "password")
            tel = _pick(record, "tel", "Tel", "contact")
            is_admin = _to_bool(_pick(record, "IsAdmin", "is_admin", "isAdmin") or "0")
            if password is None:
                errors.append(f"Record {index} ({student_id}): missing password")
                continue
            ok, message = user_service.register_user(
                str(student_id or ""), str(name or ""), str(password), str(tel) if tel else None)
            if not ok:
                errors.append(f"Record {index} ({student_id}): {message}")
                continue
            if is_admin:
                user_service.set_user_role(str(student_id), True)
            imported += 1
        log_operation("IMPORT_USERS", current_operator_id(),
                      f"Imported {imported} users from {file_path}; {len(errors)} failed")
        return True, self._summary("users", imported, errors)

    def import_books(self, file_path):
        """Import books from JSON or CSV. Returns (success, message)."""
        records, error = _read_records(file_path)
        if records is None:
            return False, error
        imported, errors = 0, []
        for index, record in enumerate(records, start=1):
            if not isinstance(record, dict):
                errors.append(f"Record {index}: not an object")
                continue
            book_id = _pick(record, "BookId", "book_id", "bookId", "ISBN")
            ok, message = book_service.add_book(
                book_name=str(_pick(record, "BookName", "book_name", "title") or ""),
                book_id=str(book_id or ""),
                auth=str(_pick(record, "Auth", "author") or ""),
                category=_pick(record, "Category", "category"),
                publisher=_pick(record, "Publisher", "publisher"),
                publish_time=_pick(record, "PublishTime", "publish_time"),
                num_storage=_to_int(_pick(record, "NumStorage", "num_storage", "stock"), 0),
            )
            if ok:
                imported += 1
            else:
                errors.append(f"Record {index} ({book_id}): {message}")
        log_operation("IMPORT_BOOKS", current_operator_id(),
                      f"Imported {imported} books from {file_path}; {len(errors)} failed")
        return True, self._summary("books", imported, errors)

    @staticmethod
    def _summary(kind, imported, errors):
        lines = [f"Import finished: {imported} {kind} imported, {len(errors)} failed."]
        for error in errors[:MAX_REPORTED_ERRORS]:
            lines.append(f"  - {error}")
        if len(errors) > MAX_REPORTED_ERRORS:
            lines.append(f"  ... and {len(errors) - MAX_REPORTED_ERRORS} more errors.")
        return "\n".join(lines)


import_export_service = ImportExportService()
