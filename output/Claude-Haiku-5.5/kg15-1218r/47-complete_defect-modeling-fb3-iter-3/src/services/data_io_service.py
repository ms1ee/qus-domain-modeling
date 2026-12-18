"""Import and export of users and books in JSON and CSV formats."""
import csv
import json
import os
from datetime import datetime

from config.settings import FILE_PATHS
from services.auth_service import auth_service
from services.book_service import book_service
from services.user_service import user_service
from utils.logger import log_error, log_operation

BOOK_ALIASES = {
    "bookname": "book_name", "title": "book_name",
    "bookid": "book_id", "id": "book_id", "isbn": "book_id",
    "auth": "auth", "author": "auth",
    "category": "category",
    "publisher": "publisher",
    "publishtime": "publish_time", "publicationtime": "publish_time",
    "numstorage": "num_storage", "stock": "num_storage", "quantity": "num_storage",
}

USER_ALIASES = {
    "studentid": "student_id", "id": "student_id",
    "name": "name",
    "password": "password", "pwd": "password",
    "tel": "tel", "contact": "tel", "phone": "tel",
    "isadmin": "is_admin", "admin": "is_admin",
}


def _text(value):
    return "" if value is None else str(value).strip()


def _norm_key(key):
    return str(key).lower().replace("_", "").replace(" ", "")


def _map_fields(record, aliases):
    result = {}
    for key, value in record.items():
        canonical = aliases.get(key)
        if canonical and canonical not in result:
            result[canonical] = value
    return result


def _flag(value):
    if value is None:
        return 0
    return 1 if str(value).strip().lower() in ("1", "true", "yes", "y", "admin", "administrator") else 0


class DataIOService:
    """Export user/book data and import data files."""

    def _default_path(self, prefix, extension):
        os.makedirs(FILE_PATHS["export_dir"], exist_ok=True)
        stamp = datetime.now().strftime("%Y%m%d_%H%M%S")
        return os.path.join(FILE_PATHS["export_dir"], f"{prefix}_{stamp}.{extension}")

    def export_users_csv(self, path=None):
        """Export users to CSV (passwords are never exported). Returns path or None."""
        try:
            target = path or self._default_path("users", "csv")
            users = user_service.get_all_users()
            with open(target, "w", newline="", encoding="utf-8-sig") as handle:
                writer = csv.writer(handle)
                writer.writerow(["StudentId", "Name", "IsAdmin", "tel", "CreateTime", "UpdateTime"])
                for user in users:
                    data = user.to_export_dict()
                    writer.writerow([data["StudentId"], data["Name"], data["IsAdmin"],
                                     data["tel"], data["CreateTime"], data["UpdateTime"]])
            log_operation("EXPORT_USERS", auth_service.operator_id(), f"file={target}")
            return target
        except (OSError, csv.Error) as exc:
            log_error("export_users_csv", str(exc))
            return None

    def export_books_json(self, path=None):
        """Export books to JSON. Returns path or None."""
        try:
            target = path or self._default_path("books", "json")
            books = [book.to_dict() for book in book_service.get_all_books()]
            with open(target, "w", encoding="utf-8") as handle:
                json.dump(books, handle, ensure_ascii=False, indent=2)
            log_operation("EXPORT_BOOKS", auth_service.operator_id(), f"file={target}")
            return target
        except (OSError, TypeError, ValueError) as exc:
            log_error("export_books_json", str(exc))
            return None

    def _load_records(self, path):
        path = _text(path).strip('"')
        if not os.path.isfile(path):
            raise FileNotFoundError(f"File not found: {path}")
        extension = os.path.splitext(path)[1].lower()
        with open(path, "r", encoding="utf-8-sig", newline="") as handle:
            if extension == ".json":
                payload = json.load(handle)
                if isinstance(payload, dict):
                    payload = next((v for v in payload.values() if isinstance(v, list)), [])
                if not isinstance(payload, list):
                    raise ValueError("JSON content must be a list of records.")
                raw_records = payload
            elif extension == ".csv":
                raw_records = list(csv.DictReader(handle))
            else:
                raise ValueError("Unsupported file type. Use .json or .csv.")
        return [{_norm_key(k): v for k, v in record.items()}
                for record in raw_records if isinstance(record, dict)]

    @staticmethod
    def _load_error(exc):
        if isinstance(exc, FileNotFoundError):
            return str(exc)
        if isinstance(exc, PermissionError):
            return "Permission denied while reading the file."
        return f"Invalid file content: {exc}"

    @staticmethod
    def _summary(kind, added, failed):
        message = f"Import of {kind} finished: {added} added, {len(failed)} failed."
        if failed:
            message += " Errors: " + "; ".join(failed[:5])
            if len(failed) > 5:
                message += f" (and {len(failed) - 5} more)"
        return message

    def import_books(self, path):
        """Import books from a JSON or CSV file. Returns (bool, str)."""
        try:
            records = self._load_records(path)
        except (OSError, ValueError, csv.Error) as exc:
            return False, self._load_error(exc)
        added, failed = 0, []
        for index, record in enumerate(records, start=1):
            data = _map_fields(record, BOOK_ALIASES)
            ok, msg = book_service.add_book(
                book_name=_text(data.get("book_name")),
                book_id=_text(data.get("book_id")),
                auth=_text(data.get("auth")),
                category=_text(data.get("category")) or None,
                publisher=_text(data.get("publisher")) or None,
                publish_time=_text(data.get("publish_time")) or None,
                num_storage=_text(data.get("num_storage")) or "0",
            )
            if ok:
                added += 1
            else:
                failed.append(f"record {index}: {msg}")
        return True, self._summary("books", added, failed)

    def import_users(self, path):
        """Import users from a JSON or CSV file. Returns (bool, str)."""
        try:
            records = self._load_records(path)
        except (OSError, ValueError, csv.Error) as exc:
            return False, self._load_error(exc)
        added, failed = 0, []
        for index, record in enumerate(records, start=1):
            data = _map_fields(record, USER_ALIASES)
            ok, msg = user_service.create_user(
                student_id=_text(data.get("student_id")),
                name=_text(data.get("name")),
                password=_text(data.get("password")),
                tel=_text(data.get("tel")) or None,
                is_admin=_flag(data.get("is_admin")),
            )
            if ok:
                added += 1
            else:
                failed.append(f"record {index}: {msg}")
        return True, self._summary("users", added, failed)


data_io_service = DataIOService()
