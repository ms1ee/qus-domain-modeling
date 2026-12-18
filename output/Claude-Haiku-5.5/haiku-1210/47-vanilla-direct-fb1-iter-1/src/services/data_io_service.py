"""Import and export of user and book data in JSON and CSV formats."""
import csv
import json
import os
import re

from services.auth_service import auth_service
from services.book_service import book_service
from services.user_service import user_service
from utils.database import DatabaseError, db_manager
from utils.encrypt import encryptor
from utils.logger import log_error, log_operation
from utils.validators import validator

HASH_PATTERN = re.compile(r"^[0-9a-fA-F]{32}$")
USER_EXPORT_FIELDS = ["StudentId", "Name", "Password", "IsAdmin", "tel"]
BOOK_EXPORT_FIELDS = ["BookName", "BookId", "Auth", "Category", "Publisher", "PublishTime", "NumStorage"]


def _pick(record, *aliases):
    """Return the first matching field (case-insensitive) as a stripped string."""
    lowered = {str(key).strip().lower(): value for key, value in record.items()}
    for alias in aliases:
        if alias in lowered:
            value = lowered[alias]
            return "" if value is None else str(value).strip()
    return ""


def _ensure_parent(path):
    directory = os.path.dirname(path)
    if directory:
        os.makedirs(directory, exist_ok=True)


def _file_error(path, exc):
    if isinstance(exc, FileNotFoundError):
        message = f"File not found: {path}"
    elif isinstance(exc, PermissionError):
        message = f"Permission denied: {path}"
    else:
        message = f"File operation failed: {exc}"
    log_error("FILE_IO", message)
    return message


class DataIOService:
    """Exports users (CSV) and books (JSON); imports users or books from JSON or CSV."""

    def export_users_csv(self, path):
        try:
            rows = db_manager.execute_query(
                "SELECT StudentId, Name, Password, IsAdmin, tel FROM user ORDER BY StudentId"
            )
            _ensure_parent(path)
            with open(path, "w", newline="", encoding="utf-8") as handle:
                writer = csv.DictWriter(handle, fieldnames=USER_EXPORT_FIELDS)
                writer.writeheader()
                writer.writerows(rows)
        except DatabaseError:
            return False, "Export failed because of a database error."
        except (OSError, csv.Error) as exc:
            return False, _file_error(path, exc)
        log_operation("EXPORT", auth_service.actor_id(), f"Exported {len(rows)} users to {path}")
        return True, f"Exported {len(rows)} user(s) to {path}."

    def export_books_json(self, path):
        try:
            rows = db_manager.execute_query(
                "SELECT BookName, BookId, Auth, Category, Publisher, PublishTime, NumStorage "
                "FROM book ORDER BY BookId"
            )
            _ensure_parent(path)
            with open(path, "w", encoding="utf-8") as handle:
                json.dump(rows, handle, ensure_ascii=False, indent=2)
        except DatabaseError:
            return False, "Export failed because of a database error."
        except OSError as exc:
            return False, _file_error(path, exc)
        log_operation("EXPORT", auth_service.actor_id(), f"Exported {len(rows)} books to {path}")
        return True, f"Exported {len(rows)} book(s) to {path}."

    def import_records(self, path, kind):
        """Import 'users' or 'books' from a .json or .csv file. Returns (bool, message)."""
        if kind not in ("users", "books"):
            return False, "Unknown import type."
        try:
            records = self._read_records(path, kind)
        except json.JSONDecodeError as exc:
            return False, f"Invalid JSON file: {exc}"
        except UnicodeDecodeError:
            return False, "The file must be UTF-8 encoded."
        except csv.Error as exc:
            return False, f"Invalid CSV file: {exc}"
        except ValueError as exc:
            return False, str(exc)
        except OSError as exc:
            return False, _file_error(path, exc)

        imported, skipped, problems = 0, 0, []
        for index, record in enumerate(records, start=1):
            if kind == "users":
                ok, reason = self._import_user(record)
            else:
                ok, reason = self._import_book(record)
            if ok:
                imported += 1
            else:
                skipped += 1
                problems.append(f"record {index}: {reason}")
        log_operation("IMPORT", auth_service.actor_id(),
                      f"Imported {imported} {kind} from {path}; skipped {skipped}")
        summary = f"Imported {imported} {kind} record(s); skipped {skipped}."
        for problem in problems[:10]:
            summary += f"\n    - {problem}"
        if len(problems) > 10:
            summary += f"\n    ... and {len(problems) - 10} more."
        return True, summary

    def _read_records(self, path, kind):
        extension = os.path.splitext(path)[1].lower()
        with open(path, "r", encoding="utf-8-sig", newline="") as handle:
            if extension == ".json":
                data = json.load(handle)
                if isinstance(data, dict):
                    data = data.get(kind, [])
                if not isinstance(data, list):
                    raise ValueError("JSON must contain a list of records.")
                return [item for item in data if isinstance(item, dict)]
            if extension == ".csv":
                return [dict(row) for row in csv.DictReader(handle)]
        raise ValueError("Unsupported file type. Use a .json or .csv file.")

    def _import_user(self, record):
        student_id = _pick(record, "studentid", "student_id", "id")
        name = _pick(record, "name")
        password = _pick(record, "password")
        role = _pick(record, "isadmin", "is_admin", "admin").lower()
        tel = _pick(record, "tel", "contact", "phone", "email")

        valid, error = validator.validate_student_id(student_id)
        if not valid:
            return False, f"{student_id or '(blank)'}: {error}"
        valid, error = validator.validate_name(name)
        if not valid:
            return False, f"{student_id}: {error}"
        if HASH_PATTERN.match(password):
            stored_password = password.lower()
        else:
            valid, error = validator.validate_password(password)
            if not valid:
                return False, f"{student_id}: {error}"
            stored_password = encryptor.md5_hash(password)
        if tel:
            valid, error = validator.validate_tel(tel)
            if not valid:
                return False, f"{student_id}: {error}"
        if user_service.get_user_by_id(student_id) is not None:
            return False, f"{student_id}: already exists"
        is_admin = 1 if role in ("1", "true", "yes", "y", "admin") else 0
        try:
            db_manager.execute_update(
                "INSERT INTO user (StudentId, Name, Password, IsAdmin, tel) VALUES (?, ?, ?, ?, ?)",
                (student_id, name, stored_password, is_admin, tel or None),
            )
        except DatabaseError:
            return False, f"{student_id}: database error"
        return True, ""

    def _import_book(self, record):
        book_id = _pick(record, "bookid", "book_id", "id", "isbn")
        ok, message = book_service.add_book(
            _pick(record, "bookname", "book_name", "title"),
            book_id,
            _pick(record, "auth", "author"),
            _pick(record, "category") or None,
            _pick(record, "publisher") or None,
            _pick(record, "publishtime", "publish_time", "publish_date", "date") or None,
            _pick(record, "numstorage", "num_storage", "stock", "quantity") or "0",
        )
        if ok:
            return True, ""
        return False, f"{book_id or '(blank)'}: {message}"


data_io_service = DataIOService()
