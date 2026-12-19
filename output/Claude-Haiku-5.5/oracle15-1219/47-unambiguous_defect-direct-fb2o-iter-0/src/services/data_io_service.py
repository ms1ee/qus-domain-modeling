"""Data import/export: users to CSV, books to JSON, and importing books or users from JSON/CSV."""
import csv
import json
import os

from services.book_service import book_service
from services.user_service import user_service
from utils.logger import log_error, log_operation

BOOK_FIELD_ALIASES = {
    "bookname": "book_name", "title": "book_name", "name": "book_name",
    "bookid": "book_id", "id": "book_id", "isbn": "book_id",
    "auth": "auth", "author": "auth",
    "category": "category",
    "publisher": "publisher",
    "publishtime": "publish_time", "publishdate": "publish_time",
    "numstorage": "num_storage", "stock": "num_storage", "quantity": "num_storage",
}

USER_FIELD_ALIASES = {
    "studentid": "student_id", "id": "student_id",
    "name": "name",
    "password": "password",
    "tel": "tel", "contact": "tel",
    "isadmin": "is_admin", "admin": "is_admin",
}

USER_EXPORT_FIELDS = ["StudentId", "Name", "IsAdmin", "tel", "CreateTime", "UpdateTime"]


def _normalize_key(key):
    return str(key).replace("_", "").replace(" ", "").lower()


def _map_record(record, aliases):
    mapped = {}
    for key, value in record.items():
        if key is None:
            continue
        normalized = _normalize_key(key)
        if normalized in aliases:
            mapped[aliases[normalized]] = value
    return mapped


def _ensure_parent(path):
    parent = os.path.dirname(os.path.abspath(path))
    os.makedirs(parent, exist_ok=True)


class DataIOService:
    """Handles data import and export operations. Methods return (success, message)."""

    def export_users_csv(self, path):
        """Export user data (without password hashes) as CSV."""
        try:
            users = user_service.get_all_users()
            _ensure_parent(path)
            with open(path, "w", newline="", encoding="utf-8-sig") as handle:
                writer = csv.DictWriter(handle, fieldnames=USER_EXPORT_FIELDS, extrasaction="ignore")
                writer.writeheader()
                for user in users:
                    writer.writerow({field: user.get(field) for field in USER_EXPORT_FIELDS})
        except PermissionError:
            log_error("export_users_csv", f"Permission denied: {path}")
            return False, f"Export failed: permission denied for {path}."
        except OSError as exc:
            log_error("export_users_csv", str(exc))
            return False, f"Export failed: {exc}"
        log_operation("export", "system", f"Users exported to {path}")
        return True, f"Exported {len(users)} users to {path}."

    def export_books_json(self, path):
        """Export book data as JSON."""
        try:
            books = book_service.get_all_books()
            _ensure_parent(path)
            with open(path, "w", encoding="utf-8") as handle:
                json.dump(books, handle, ensure_ascii=False, indent=2, default=str)
        except PermissionError:
            log_error("export_books_json", f"Permission denied: {path}")
            return False, f"Export failed: permission denied for {path}."
        except OSError as exc:
            log_error("export_books_json", str(exc))
            return False, f"Export failed: {exc}"
        log_operation("export", "system", f"Books exported to {path}")
        return True, f"Exported {len(books)} books to {path}."

    def _load_records(self, path):
        """Read records from a JSON or CSV file. Returns (records or None, message)."""
        extension = os.path.splitext(path)[1].lower()
        try:
            if extension == ".json":
                with open(path, "r", encoding="utf-8") as handle:
                    data = json.load(handle)
                if isinstance(data, dict):
                    lists = [value for value in data.values() if isinstance(value, list)]
                    if len(lists) != 1:
                        return None, "JSON object must contain exactly one list of records."
                    data = lists[0]
                if not isinstance(data, list):
                    return None, "JSON file must contain a list of records."
                return [item for item in data if isinstance(item, dict)], ""
            if extension == ".csv":
                with open(path, "r", encoding="utf-8-sig", newline="") as handle:
                    return list(csv.DictReader(handle)), ""
            return None, "Unsupported file type. Use a .json or .csv file."
        except FileNotFoundError:
            return None, f"File not found: {path}"
        except PermissionError:
            return None, f"Permission denied: {path}"
        except json.JSONDecodeError as exc:
            return None, f"Invalid JSON format: {exc}"
        except (UnicodeDecodeError, csv.Error, OSError) as exc:
            return None, f"Cannot read file: {exc}"

    def import_books(self, path):
        """Import books from JSON or CSV. Duplicate or invalid rows are skipped and reported."""
        records, message = self._load_records(path)
        if records is None:
            log_error("import_books", message)
            return False, message
        added = 0
        errors = []
        for index, record in enumerate(records, 1):
            data = _map_record(record, BOOK_FIELD_ALIASES)
            ok, result = book_service.add_book(
                book_name=data.get("book_name"),
                book_id=data.get("book_id"),
                auth=data.get("auth"),
                category=data.get("category") or None,
                publisher=data.get("publisher") or None,
                publish_time=data.get("publish_time") or None,
                num_storage=data.get("num_storage") or 0,
            )
            if ok:
                added += 1
            elif len(errors) < 5:
                errors.append(f"row {index}: {result}")
        skipped = len(records) - added
        summary = f"Import finished: {added} books added, {skipped} skipped."
        if errors:
            summary += " First problems: " + "; ".join(errors)
        log_operation("import", "system", f"Books imported from {path}: {added} added, {skipped} skipped")
        return True, summary

    def import_users(self, path):
        """Import users from JSON or CSV. Passwords in the file are plain text and are hashed on import."""
        records, message = self._load_records(path)
        if records is None:
            log_error("import_users", message)
            return False, message
        added = 0
        errors = []
        for index, record in enumerate(records, 1):
            data = _map_record(record, USER_FIELD_ALIASES)
            ok, result = user_service.register_user(
                data.get("student_id"), data.get("name"), data.get("password") or "", data.get("tel") or None
            )
            if ok:
                added += 1
                if str(data.get("is_admin", "")).strip().lower() in ("1", "true", "yes", "y"):
                    user_service.set_user_role(data.get("student_id"), True)
            elif len(errors) < 5:
                errors.append(f"row {index}: {result}")
        skipped = len(records) - added
        summary = f"Import finished: {added} users added, {skipped} skipped."
        if errors:
            summary += " First problems: " + "; ".join(errors)
        log_operation("import", "system", f"Users imported from {path}: {added} added, {skipped} skipped")
        return True, summary


data_io_service = DataIOService()
