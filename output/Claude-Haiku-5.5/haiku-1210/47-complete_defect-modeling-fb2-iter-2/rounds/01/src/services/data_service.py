"""Batch import and export of user and book data (JSON and CSV)."""
import csv
import json
import os
from datetime import datetime

from config.settings import FILE_PATHS
from services.book_service import book_service
from services.user_service import user_service
from utils.database import DB_ERROR_MESSAGE, guarded
from utils.logger import current_actor, log_error, log_operation


def _normalize(record):
    """Lower-case keys without underscores/spaces so snake_case and PascalCase both work."""
    if not isinstance(record, dict):
        return None
    normalized = {}
    for key, value in record.items():
        name = str(key).strip().lower().replace("_", "").replace(" ", "")
        normalized[name] = "" if value is None else str(value).strip()
    return normalized


def _get(record, *names):
    for name in names:
        value = record.get(name)
        if value:
            return value
    return ""


class DataService:
    """Exports and imports data files. File errors are reported as None/False."""

    @staticmethod
    def _default_path(name, extension):
        stamp = datetime.now().strftime("%Y%m%d_%H%M%S")
        return os.path.join(FILE_PATHS["export_dir"], f"{name}_{stamp}.{extension}")

    @guarded(lambda: None)
    def export_users_csv(self, path=None):
        """Export users to CSV (password hashes are excluded). Returns the file path or None."""
        users = user_service.get_all_users()
        target = path or self._default_path("users", "csv")
        os.makedirs(os.path.dirname(os.path.abspath(target)), exist_ok=True)
        with open(target, "w", newline="", encoding="utf-8") as handle:
            writer = csv.writer(handle)
            writer.writerow(["StudentId", "Name", "IsAdmin", "Tel", "CreateTime"])
            for user in users:
                writer.writerow([user.student_id, user.name, user.is_admin,
                                 user.tel or "", user.create_time or ""])
        log_operation("EXPORT_USERS", current_actor(), f"file={target}, count={len(users)}")
        return target

    @guarded(lambda: None)
    def export_books_json(self, path=None):
        """Export books to JSON. Returns the file path or None."""
        books = book_service.get_all_books()
        target = path or self._default_path("books", "json")
        os.makedirs(os.path.dirname(os.path.abspath(target)), exist_ok=True)
        payload = [
            {
                "BookName": b.title,
                "BookId": b.book_id,
                "Auth": b.author,
                "Category": b.category,
                "Publisher": b.publisher,
                "PublishTime": b.publish_time,
                "NumStorage": b.num_storage,
                "NumCanBorrow": b.num_can_borrow,
                "NumBookinged": b.num_booked,
            }
            for b in books
        ]
        with open(target, "w", encoding="utf-8") as handle:
            json.dump(payload, handle, ensure_ascii=False, indent=2)
        log_operation("EXPORT_BOOKS", current_actor(), f"file={target}, count={len(books)}")
        return target

    @staticmethod
    def _load_records(file_path, collection_key):
        """Read records from a .json or .csv file. Raises OSError/ValueError on problems."""
        extension = os.path.splitext(file_path)[1].lower()
        if extension == ".json":
            with open(file_path, encoding="utf-8") as handle:
                data = json.load(handle)
            if isinstance(data, dict):
                data = data.get(collection_key, [])
            if not isinstance(data, list):
                raise ValueError("JSON content must be a list of records.")
            return data
        if extension == ".csv":
            with open(file_path, newline="", encoding="utf-8-sig") as handle:
                return list(csv.DictReader(handle))
        raise ValueError("Unsupported file type. Use a .json or .csv file.")

    def _read_file(self, file_path, collection_key):
        """Return (records, error_message)."""
        try:
            raw_records = self._load_records(file_path, collection_key)
        except FileNotFoundError:
            return None, f"File not found: {file_path}"
        except PermissionError:
            return None, f"Permission denied while reading: {file_path}"
        except (OSError, ValueError) as exc:
            log_error("read_import_file", str(exc))
            return None, f"Cannot read the file: {exc}"
        records = [_normalize(r) for r in raw_records]
        return [r for r in records if r is not None], None

    @guarded(lambda: (False, DB_ERROR_MESSAGE))
    def import_books(self, file_path):
        records, error = self._read_file(file_path, "books")
        if error:
            return False, error
        if not records:
            return False, "No book records were found in the file."
        imported = 0
        errors = []
        for index, rec in enumerate(records, start=1):
            ok, msg = book_service.add_book(
                _get(rec, "bookname", "title"),
                _get(rec, "bookid", "isbn", "id"),
                _get(rec, "auth", "author"),
                _get(rec, "category") or None,
                _get(rec, "publisher") or None,
                _get(rec, "publishtime", "publicationtime") or None,
                _get(rec, "numstorage", "stock", "quantity") or "0",
            )
            if ok:
                imported += 1
            else:
                errors.append(f"record {index}: {msg}")
        summary = f"Book import finished: {imported} imported, {len(errors)} failed."
        for line in errors[:5]:
            summary += f"\n    - {line}"
        log_operation("IMPORT_BOOKS", current_actor(), f"file={file_path}, imported={imported}")
        return imported > 0, summary

    @guarded(lambda: (False, DB_ERROR_MESSAGE))
    def import_users(self, file_path):
        """Import users. Passwords in the file are treated as plain text and hashed on import."""
        records, error = self._read_file(file_path, "users")
        if error:
            return False, error
        if not records:
            return False, "No user records were found in the file."
        imported = 0
        errors = []
        for index, rec in enumerate(records, start=1):
            is_admin = _get(rec, "isadmin", "admin", "role").lower() in ("1", "true", "yes", "admin")
            ok, msg = user_service.create_user(
                _get(rec, "studentid", "id"),
                _get(rec, "name"),
                _get(rec, "password", "pwd"),
                tel=_get(rec, "tel", "contact") or None,
                is_admin=is_admin,
            )
            if ok:
                imported += 1
            else:
                errors.append(f"record {index}: {msg}")
        summary = f"User import finished: {imported} imported, {len(errors)} failed."
        for line in errors[:5]:
            summary += f"\n    - {line}"
        log_operation("IMPORT_USERS", current_actor(), f"file={file_path}, imported={imported}")
        return imported > 0, summary


data_service = DataService()
