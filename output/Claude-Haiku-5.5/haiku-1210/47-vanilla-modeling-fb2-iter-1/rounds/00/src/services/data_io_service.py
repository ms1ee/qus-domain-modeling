"""Import and export of user and book data in JSON and CSV formats."""

import csv
import json
import re
from pathlib import Path

from config import settings
from services.book_service import book_service
from services.user_service import user_service
from utils.logger import log_error, log_operation

_BOOK_KEYS = {
    "bookname": "book_name", "title": "book_name",
    "bookid": "book_id",
    "auth": "auth", "author": "auth",
    "category": "category",
    "publisher": "publisher",
    "publishtime": "publish_time", "publicationdate": "publish_time",
    "numstorage": "num_storage", "stock": "num_storage", "quantity": "num_storage",
}

_USER_KEYS = {
    "studentid": "student_id",
    "name": "name",
    "password": "password",
    "tel": "tel", "contact": "tel",
    "isadmin": "is_admin", "admin": "is_admin",
}


def _text(value) -> str:
    return "" if value is None else str(value).strip()


def _to_bool(value) -> bool:
    if isinstance(value, bool):
        return value
    return str(value).strip().lower() in ("1", "true", "yes", "y", "admin")


class DataIOService:
    """Exports users (CSV) and books (JSON); imports books and users (JSON/CSV).

    Functions returning a path or data return None on file errors and store a
    user-friendly reason in ``last_error``.
    """

    def __init__(self):
        self.last_error = ""

    def _fail(self, operation, message, exc=None):
        self.last_error = message
        log_error(operation, f"{message} {exc or ''}".strip())
        return None

    def export_users_csv(self, path=None):
        target = Path(path) if path else settings.EXPORT_DIR / "users_export.csv"
        fields = ["StudentId", "Name", "IsAdmin", "tel", "CreateTime", "UpdateTime"]
        try:
            users = user_service.get_all_users()
            target.parent.mkdir(parents=True, exist_ok=True)
            with open(target, "w", newline="", encoding="utf-8-sig") as handle:
                writer = csv.DictWriter(handle, fieldnames=fields)
                writer.writeheader()
                for user in users:
                    writer.writerow({
                        "StudentId": user.student_id,
                        "Name": user.name,
                        "IsAdmin": int(user.is_admin),
                        "tel": user.tel or "",
                        "CreateTime": user.create_time or "",
                        "UpdateTime": user.update_time or "",
                    })
        except PermissionError as exc:
            return self._fail("export users", "Permission denied while writing the export file.", exc)
        except OSError as exc:
            return self._fail("export users", "Could not write the export file.", exc)
        log_operation("export users", "admin", f"file={target}")
        return str(target)

    def export_books_json(self, path=None):
        target = Path(path) if path else settings.EXPORT_DIR / "books_export.json"
        try:
            books = book_service.get_all_books()
            records = [
                {
                    "BookName": b.book_name,
                    "BookId": b.book_id,
                    "Auth": b.author,
                    "Category": b.category or "",
                    "Publisher": b.publisher or "",
                    "PublishTime": b.publish_time or "",
                    "NumStorage": b.num_storage,
                    "NumCanBorrow": b.num_can_borrow,
                    "NumBookinged": b.num_bookinged,
                }
                for b in books
            ]
            target.parent.mkdir(parents=True, exist_ok=True)
            with open(target, "w", encoding="utf-8") as handle:
                json.dump(records, handle, ensure_ascii=False, indent=2)
        except PermissionError as exc:
            return self._fail("export books", "Permission denied while writing the export file.", exc)
        except OSError as exc:
            return self._fail("export books", "Could not write the export file.", exc)
        log_operation("export books", "admin", f"file={target}")
        return str(target)

    def _load_records(self, path):
        target = Path(path)
        try:
            if not target.is_file():
                return self._fail("import", f"File not found: {path}")
            suffix = target.suffix.lower()
            if suffix == ".json":
                with open(target, "r", encoding="utf-8-sig") as handle:
                    data = json.load(handle)
                if isinstance(data, dict):
                    for key in ("books", "users", "records", "data"):
                        if isinstance(data.get(key), list):
                            data = data[key]
                            break
                if not isinstance(data, list):
                    return self._fail("import", "The JSON file must contain a list of records.")
                return [dict(item) for item in data if isinstance(item, dict)]
            if suffix == ".csv":
                with open(target, "r", newline="", encoding="utf-8-sig") as handle:
                    return [dict(row) for row in csv.DictReader(handle)]
            return self._fail("import", "Unsupported file format. Use a .json or .csv file.")
        except FileNotFoundError as exc:
            return self._fail("import", f"File not found: {path}", exc)
        except PermissionError as exc:
            return self._fail("import", "Permission denied while reading the file.", exc)
        except (OSError, ValueError, csv.Error) as exc:
            return self._fail("import", "The file could not be parsed. Check its format.", exc)

    @staticmethod
    def _normalize(record, mapping) -> dict:
        result = {}
        for key, value in record.items():
            canonical = mapping.get(re.sub(r"[\s_\-]", "", str(key)).lower())
            if canonical:
                result[canonical] = value
        return result

    def import_books(self, path):
        """Import books from a JSON or CSV file. Returns (added_count, errors) or None."""
        records = self._load_records(path)
        if records is None:
            return None
        added = 0
        errors = []
        for index, record in enumerate(records, start=1):
            data = self._normalize(record, _BOOK_KEYS)
            stock = data.get("num_storage")
            if isinstance(stock, float) and stock.is_integer():
                stock = int(stock)
            ok, message = book_service.add_book(
                book_name=_text(data.get("book_name")),
                book_id=_text(data.get("book_id")),
                auth=_text(data.get("auth")),
                category=_text(data.get("category")) or None,
                publisher=_text(data.get("publisher")) or None,
                publish_time=_text(data.get("publish_time")) or None,
                num_storage=stock if stock not in (None, "") else 0,
            )
            if ok:
                added += 1
            else:
                errors.append(f"Record {index}: {message}")
        log_operation("import books", "admin", f"file={path}, added={added}, errors={len(errors)}")
        return added, errors

    def import_users(self, path):
        """Import users from a JSON or CSV file. Returns (added_count, errors) or None.

        Passwords in the file are plain text and are hashed with MD5 on import.
        """
        records = self._load_records(path)
        if records is None:
            return None
        added = 0
        errors = []
        for index, record in enumerate(records, start=1):
            data = self._normalize(record, _USER_KEYS)
            ok, message = user_service.create_user(
                _text(data.get("student_id")),
                _text(data.get("name")),
                data.get("password") if data.get("password") is not None else "",
                _text(data.get("tel")) or None,
                is_admin=_to_bool(data.get("is_admin", False)),
            )
            if ok:
                added += 1
            else:
                errors.append(f"Record {index}: {message}")
        log_operation("import users", "admin", f"file={path}, added={added}, errors={len(errors)}")
        return added, errors


data_io_service = DataIOService()
