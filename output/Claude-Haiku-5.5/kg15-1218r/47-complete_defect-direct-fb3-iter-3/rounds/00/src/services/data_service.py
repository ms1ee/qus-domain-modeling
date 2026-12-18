"""Import and export of user and book data in JSON and CSV formats."""
import csv
import datetime
import json
import os

from config.settings import EXPORT_DIR, ensure_directories
from services.book_service import book_service
from services.user_service import user_service
from utils.database import DatabaseError, db_manager
from utils.logger import log_error, log_operation

USER_EXPORT_FIELDS = ["StudentId", "Name", "IsAdmin", "tel", "CreateTime"]

BOOK_KEY_MAP = {
    "bookname": "book_name", "title": "book_name",
    "bookid": "book_id", "id": "book_id", "isbn": "book_id",
    "auth": "auth", "author": "auth",
    "category": "category",
    "publisher": "publisher",
    "publishtime": "publish_time", "publishdate": "publish_time", "publicationtime": "publish_time",
    "numstorage": "num_storage", "stock": "num_storage", "quantity": "num_storage",
}

USER_KEY_MAP = {
    "studentid": "student_id", "id": "student_id",
    "name": "name",
    "password": "password",
    "tel": "tel", "contact": "tel",
    "isadmin": "is_admin", "admin": "is_admin",
}


def _default_path(name, extension):
    ensure_directories()
    stamp = datetime.datetime.now().strftime("%Y%m%d_%H%M%S")
    return os.path.join(EXPORT_DIR, f"{name}_{stamp}.{extension}")


def _map_record(raw, key_map):
    result = {}
    for key, value in raw.items():
        if key is None:
            continue
        normalized = str(key).lower().replace("_", "").replace(" ", "")
        if normalized in key_map:
            result[key_map[normalized]] = value
    return result


def _as_bool(value):
    return str(value).strip().lower() in ("1", "true", "yes", "y")


class DataService:
    """Imports and exports user and book data."""

    def export_users_csv(self, path=None):
        """Export users to CSV (password hashes are never exported). Returns (bool, message)."""
        try:
            users = db_manager.execute_query(
                "SELECT StudentId, Name, IsAdmin, tel, CreateTime FROM user ORDER BY StudentId"
            )
        except DatabaseError as exc:
            return False, f"Could not read users: {exc}"
        target = path or _default_path("users", "csv")
        try:
            os.makedirs(os.path.dirname(os.path.abspath(target)), exist_ok=True)
            with open(target, "w", newline="", encoding="utf-8") as handle:
                writer = csv.DictWriter(handle, fieldnames=USER_EXPORT_FIELDS)
                writer.writeheader()
                writer.writerows(users)
        except OSError as exc:
            log_error("export_users", str(exc))
            return False, f"Could not write file: {exc}"
        log_operation("EXPORT_USERS", "admin", f"Exported {len(users)} users to {target}")
        return True, f"Exported {len(users)} user(s) to {target}"

    def export_books_json(self, path=None):
        """Export all books to JSON. Returns (bool, message)."""
        try:
            books = db_manager.execute_query("SELECT * FROM book ORDER BY BookId")
        except DatabaseError as exc:
            return False, f"Could not read books: {exc}"
        target = path or _default_path("books", "json")
        try:
            os.makedirs(os.path.dirname(os.path.abspath(target)), exist_ok=True)
            with open(target, "w", encoding="utf-8") as handle:
                json.dump(books, handle, ensure_ascii=False, indent=2, default=str)
        except OSError as exc:
            log_error("export_books", str(exc))
            return False, f"Could not write file: {exc}"
        log_operation("EXPORT_BOOKS", "admin", f"Exported {len(books)} books to {target}")
        return True, f"Exported {len(books)} book(s) to {target}"

    def _read_records(self, path):
        """Return (records, error). Supports JSON (list or dict holding a list) and CSV."""
        if not path:
            return None, "No file path was given."
        extension = os.path.splitext(path)[1].lower()
        try:
            if extension == ".json":
                with open(path, encoding="utf-8") as handle:
                    data = json.load(handle)
                if isinstance(data, dict):
                    data = next((value for value in data.values() if isinstance(value, list)), None)
                if not isinstance(data, list):
                    return None, "JSON file must contain a list of records."
                records = [item for item in data if isinstance(item, dict)]
            elif extension == ".csv":
                with open(path, newline="", encoding="utf-8-sig") as handle:
                    records = list(csv.DictReader(handle))
            else:
                return None, "Unsupported file type. Use a .json or .csv file."
        except FileNotFoundError:
            return None, f"File not found: {path}"
        except PermissionError:
            return None, f"Permission denied when reading: {path}"
        except json.JSONDecodeError as exc:
            return None, f"Invalid JSON format: {exc}"
        except (OSError, UnicodeDecodeError, csv.Error) as exc:
            log_error("read_records", str(exc))
            return None, f"Could not read file: {exc}"
        return records, None

    def import_books(self, path):
        """Import books from JSON or CSV. Returns (bool, message, imported_count)."""
        records, error = self._read_records(path)
        if error:
            return False, error, 0
        imported, failures = 0, []
        for index, raw in enumerate(records, start=1):
            row = _map_record(raw, BOOK_KEY_MAP)
            ok, message = book_service.add_book(
                row.get("book_name"),
                row.get("book_id"),
                row.get("auth"),
                category=row.get("category") or None,
                publisher=row.get("publisher") or None,
                publish_time=row.get("publish_time") or None,
                num_storage=row.get("num_storage") or 0,
            )
            if ok:
                imported += 1
            else:
                failures.append(f"record {index}: {message}")
        return True, self._summary("book", imported, len(records), failures), imported

    def import_users(self, path):
        """Import users from JSON or CSV. Returns (bool, message, imported_count)."""
        records, error = self._read_records(path)
        if error:
            return False, error, 0
        imported, failures = 0, []
        for index, raw in enumerate(records, start=1):
            row = _map_record(raw, USER_KEY_MAP)
            ok, message = user_service.add_user(
                row.get("student_id"),
                row.get("name"),
                row.get("password"),
                tel=row.get("tel") or None,
                is_admin=_as_bool(row.get("is_admin")),
            )
            if ok:
                imported += 1
            else:
                failures.append(f"record {index}: {message}")
        return True, self._summary("user", imported, len(records), failures), imported

    @staticmethod
    def _summary(label, imported, total, failures):
        text = f"Imported {imported} of {total} {label} record(s)."
        if failures:
            text += " Skipped: " + "; ".join(failures[:5])
            if len(failures) > 5:
                text += f" ... ({len(failures) - 5} more)"
        return text


data_service = DataService()
