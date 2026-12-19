"""Import and export of user and book data in JSON and CSV formats."""

import csv
import json
import os
import re
from datetime import datetime

from config.settings import EXPORT_DIR
from services.book_service import book_service
from services.user_service import user_service
from utils.database import DB_ERRORS
from utils.logger import log_error, log_operation
from utils.validators import clean_text

_BOOK_ALIASES = {
    "bookname": "book_name", "title": "book_name", "name": "book_name",
    "bookid": "book_id", "id": "book_id", "isbn": "book_id",
    "author": "author", "auth": "author",
    "category": "category",
    "publisher": "publisher",
    "publishtime": "publish_time", "publishdate": "publish_time", "publicationtime": "publish_time",
    "numstorage": "num_storage", "stock": "num_storage", "storage": "num_storage", "quantity": "num_storage",
}

_USER_ALIASES = {
    "studentid": "student_id", "id": "student_id", "studentno": "student_id",
    "name": "name",
    "password": "password",
    "tel": "tel", "contact": "tel", "phone": "tel", "email": "tel",
    "isadmin": "is_admin", "admin": "is_admin", "role": "is_admin",
}


def _normalize_record(raw: dict, aliases: dict) -> dict:
    result = {}
    for key, value in raw.items():
        if key is None:
            continue
        canonical = aliases.get(re.sub(r"[\s_\-]", "", str(key)).lower())
        if canonical is None:
            continue
        text = clean_text(value)
        result[canonical] = text or None
    return result


class DataService:
    """Exports and imports data files. Returns None/False and logs on file errors."""

    @staticmethod
    def _default_path(kind: str, extension: str) -> str:
        stamp = datetime.now().strftime("%Y%m%d_%H%M%S")
        return os.path.join(EXPORT_DIR, f"{kind}_export_{stamp}.{extension}")

    @staticmethod
    def _prepare(path: str) -> None:
        directory = os.path.dirname(path)
        if directory:
            os.makedirs(directory, exist_ok=True)

    def export_users_csv(self, path=None):
        """Export user accounts to CSV. Password hashes are deliberately excluded."""
        path = path or self._default_path("users", "csv")
        try:
            users = user_service.get_all_users()
            self._prepare(path)
            with open(path, "w", newline="", encoding="utf-8") as handle:
                writer = csv.writer(handle)
                writer.writerow(["StudentId", "Name", "IsAdmin", "Tel", "CreateTime", "UpdateTime"])
                for user in users:
                    writer.writerow([
                        user.student_id, user.name, user.is_admin, user.tel or "",
                        user.create_time or "", user.update_time or "",
                    ])
        except (OSError, csv.Error, DB_ERRORS) as exc:
            log_error("export_users_csv", str(exc))
            return None
        log_operation("export", "admin", f"users -> {path}")
        return path

    def _book_rows(self) -> list:
        return [
            {
                "book_name": book.book_name,
                "book_id": book.book_id,
                "author": book.author,
                "category": book.category,
                "publisher": book.publisher,
                "publish_time": book.publish_time,
                "num_storage": book.num_storage,
                "num_can_borrow": book.num_can_borrow,
                "num_booked": book.num_booked,
            }
            for book in book_service.get_all_books()
        ]

    def export_books_json(self, path=None):
        path = path or self._default_path("books", "json")
        try:
            rows = self._book_rows()
            self._prepare(path)
            with open(path, "w", encoding="utf-8") as handle:
                json.dump(rows, handle, ensure_ascii=False, indent=2)
        except (OSError, DB_ERRORS, TypeError, ValueError) as exc:
            log_error("export_books_json", str(exc))
            return None
        log_operation("export", "admin", f"books -> {path}")
        return path

    def export_books_csv(self, path=None):
        path = path or self._default_path("books", "csv")
        try:
            rows = self._book_rows()
            self._prepare(path)
            fields = list(rows[0].keys()) if rows else [
                "book_name", "book_id", "author", "category", "publisher",
                "publish_time", "num_storage", "num_can_borrow", "num_booked",
            ]
            with open(path, "w", newline="", encoding="utf-8") as handle:
                writer = csv.DictWriter(handle, fieldnames=fields)
                writer.writeheader()
                writer.writerows(rows)
        except (OSError, csv.Error, DB_ERRORS) as exc:
            log_error("export_books_csv", str(exc))
            return None
        log_operation("export", "admin", f"books -> {path}")
        return path

    @staticmethod
    def _read_records(path: str):
        """Read records from a JSON or CSV file. Returns (records, error_message)."""
        try:
            extension = os.path.splitext(path)[1].lower()
            if extension == ".json":
                with open(path, encoding="utf-8") as handle:
                    data = json.load(handle)
                if isinstance(data, dict):
                    found = None
                    for key in ("books", "users", "records", "data"):
                        if isinstance(data.get(key), list):
                            found = data[key]
                            break
                    if found is None:
                        return None, "JSON file must contain a list of records."
                    data = found
                if not isinstance(data, list):
                    return None, "JSON file must contain a list of records."
                return [item for item in data if isinstance(item, dict)], ""
            if extension == ".csv":
                with open(path, newline="", encoding="utf-8-sig") as handle:
                    return [dict(row) for row in csv.DictReader(handle)], ""
            return None, "Unsupported file type. Please use a .json or .csv file."
        except FileNotFoundError:
            return None, f"File not found: {path}"
        except PermissionError:
            return None, f"Permission denied when reading: {path}"
        except ValueError as exc:
            return None, f"File content is not valid JSON/CSV text: {exc}"
        except (OSError, csv.Error) as exc:
            return None, f"Cannot read file: {exc}"

    def import_books_from_file(self, path):
        """Import books from JSON or CSV. Returns (success, summary)."""
        records, error = self._read_records(path)
        if records is None:
            log_error("import_books", error)
            return False, error
        added = 0
        failures = []
        for index, raw in enumerate(records, start=1):
            rec = _normalize_record(raw, _BOOK_ALIASES)
            ok, message = book_service.add_book(
                book_name=rec.get("book_name"),
                book_id=rec.get("book_id"),
                auth=rec.get("author"),
                category=rec.get("category"),
                publisher=rec.get("publisher"),
                publish_time=rec.get("publish_time"),
                num_storage=rec.get("num_storage") or 0,
            )
            if ok:
                added += 1
            else:
                failures.append(f"record {index}: {message}")
        summary = f"Imported {added} book(s); {len(failures)} record(s) skipped."
        if failures:
            summary += " First problems: " + " | ".join(failures[:3])
        log_operation("import", "admin", f"books from {path}: {added} added")
        return True, summary

    def import_users_from_file(self, path):
        """Import users from JSON or CSV. Passwords are hashed on import. Returns (success, summary)."""
        records, error = self._read_records(path)
        if records is None:
            log_error("import_users", error)
            return False, error
        added = 0
        failures = []
        for index, raw in enumerate(records, start=1):
            rec = _normalize_record(raw, _USER_ALIASES)
            ok, message = user_service.register_user(
                rec.get("student_id") or "",
                rec.get("name") or "",
                rec.get("password") or "",
                rec.get("tel"),
            )
            if not ok:
                failures.append(f"record {index}: {message}")
                continue
            added += 1
            if str(rec.get("is_admin") or "").lower() in ("1", "true", "yes", "y"):
                user_service.set_user_role(rec["student_id"], True)
        summary = f"Imported {added} user(s); {len(failures)} record(s) skipped."
        if failures:
            summary += " First problems: " + " | ".join(failures[:3])
        log_operation("import", "admin", f"users from {path}: {added} added")
        return True, summary


data_service = DataService()
