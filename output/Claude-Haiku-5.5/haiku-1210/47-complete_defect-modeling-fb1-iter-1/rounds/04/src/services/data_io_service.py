"""Batch import/export of users (CSV) and books (JSON), plus JSON/CSV import."""
import csv
import json
import os
import re
from datetime import datetime

from config.settings import DEFAULT_IMPORT_PASSWORD, FILE_PATHS
from services.auth_service import current_actor
from services.book_service import book_service
from services.user_service import user_service
from utils.database import DatabaseError, db_manager
from utils.logger import log_operation

USER_EXPORT_FIELDS = ["StudentId", "Name", "IsAdmin", "tel", "CreateTime"]
BOOK_EXPORT_FIELDS = ["BookName", "BookId", "Auth", "Category", "Publisher", "PublishTime",
                      "NumStorage", "NumCanBorrow", "NumBookinged"]

USER_KEY_MAP = {
    "studentid": "student_id", "id": "student_id", "name": "name", "password": "password",
    "tel": "tel", "contact": "tel", "isadmin": "is_admin", "admin": "is_admin",
}
BOOK_KEY_MAP = {
    "bookname": "book_name", "title": "book_name", "bookid": "book_id", "id": "book_id",
    "auth": "auth", "author": "auth", "category": "category", "publisher": "publisher",
    "publishtime": "publish_time", "publicationdate": "publish_time",
    "numstorage": "num_storage", "stock": "num_storage",
}


def _text(value):
    return "" if value is None else str(value).strip()


def _opt(value):
    text = _text(value)
    return text or None


def _norm_key(key):
    return re.sub(r"[\s_\-]", "", str(key)).lower()


def _os_error_message(exc):
    if isinstance(exc, FileNotFoundError):
        return "File not found. Please check the path."
    if isinstance(exc, PermissionError):
        return "Permission denied when accessing the file."
    return f"File operation failed: {exc.strerror or exc}"


class DataIOService:
    @staticmethod
    def _export_target(prefix, extension, path=None):
        if path:
            return path
        directory = FILE_PATHS["export_dir"]
        os.makedirs(directory, exist_ok=True)
        stamp = datetime.now().strftime("%Y%m%d_%H%M%S")
        return os.path.join(directory, f"{prefix}_{stamp}.{extension}")

    def export_users_csv(self, path=None):
        """Export user accounts (without password hashes) as CSV. Returns (success, message)."""
        try:
            rows = db_manager.execute_query(
                "SELECT StudentId, Name, IsAdmin, tel, CreateTime FROM user ORDER BY StudentId")
            target = self._export_target("users", "csv", path)
            os.makedirs(os.path.dirname(os.path.abspath(target)), exist_ok=True)
            with open(target, "w", newline="", encoding="utf-8") as handle:
                writer = csv.DictWriter(handle, fieldnames=USER_EXPORT_FIELDS)
                writer.writeheader()
                for row in rows:
                    writer.writerow({key: ("" if row.get(key) is None else row.get(key))
                                     for key in USER_EXPORT_FIELDS})
        except DatabaseError as exc:
            return False, str(exc)
        except OSError as exc:
            return False, _os_error_message(exc)
        log_operation("EXPORT_USERS", current_actor(), f"{len(rows)} users to {target}")
        return True, f"{len(rows)} user record(s) exported to {target}"

    def export_books_json(self, path=None):
        """Export book catalogue as JSON. Returns (success, message)."""
        try:
            rows = db_manager.execute_query(
                "SELECT BookName, BookId, Auth, Category, Publisher, PublishTime, NumStorage, "
                "NumCanBorrow, NumBookinged FROM book ORDER BY BookId")
            target = self._export_target("books", "json", path)
            os.makedirs(os.path.dirname(os.path.abspath(target)), exist_ok=True)
            data = [{key: row.get(key) for key in BOOK_EXPORT_FIELDS} for row in rows]
            with open(target, "w", encoding="utf-8") as handle:
                json.dump({"books": data}, handle, ensure_ascii=False, indent=2)
        except DatabaseError as exc:
            return False, str(exc)
        except OSError as exc:
            return False, _os_error_message(exc)
        log_operation("EXPORT_BOOKS", current_actor(), f"{len(rows)} books to {target}")
        return True, f"{len(rows)} book record(s) exported to {target}"

    def _load_records(self, path, key_map, collection_key):
        """Read JSON or CSV into normalised dicts. Raises OSError or ValueError."""
        extension = os.path.splitext(path)[1].lower()
        if extension == ".json":
            with open(path, "r", encoding="utf-8") as handle:
                data = json.load(handle)
            if isinstance(data, dict):
                data = data.get(collection_key, data)
            if not isinstance(data, list):
                raise ValueError(f"JSON file must contain a list or a '{collection_key}' list.")
            records = data
        elif extension == ".csv":
            with open(path, "r", encoding="utf-8-sig", newline="") as handle:
                records = list(csv.DictReader(handle))
        else:
            raise ValueError("Unsupported file type. Use a .json or .csv file.")
        normalised = []
        for record in records:
            if not isinstance(record, dict):
                raise ValueError("Every record must be an object.")
            normalised.append({key_map[_norm_key(k)]: v for k, v in record.items()
                               if _norm_key(k) in key_map})
        return normalised

    @staticmethod
    def _summary(kind, added, failed):
        message = f"Import of {kind} finished: {added} added, {len(failed)} failed."
        if failed:
            message += " First problems: " + "; ".join(failed[:5])
        return message

    def import_books(self, path):
        """Import books from JSON or CSV. Returns (success, message)."""
        if not path or not str(path).strip():
            return False, "Please provide a file path."
        path = str(path).strip().strip('"')
        try:
            records = self._load_records(path, BOOK_KEY_MAP, "books")
        except OSError as exc:
            return False, _os_error_message(exc)
        except ValueError as exc:
            return False, f"Invalid import file: {exc}"
        added, failed = 0, []
        for index, record in enumerate(records, start=1):
            ok, message = book_service.add_book(
                book_name=_text(record.get("book_name")),
                book_id=_text(record.get("book_id")),
                auth=_text(record.get("auth")),
                category=_opt(record.get("category")),
                publisher=_opt(record.get("publisher")),
                publish_time=_opt(record.get("publish_time")),
                num_storage=_text(record.get("num_storage")) or "0",
            )
            if ok:
                added += 1
            else:
                failed.append(f"record {index}: {message}")
        return True, self._summary("books", added, failed)

    def import_users(self, path):
        """Import users from JSON or CSV; missing passwords get a default that must be changed."""
        if not path or not str(path).strip():
            return False, "Please provide a file path."
        path = str(path).strip().strip('"')
        try:
            records = self._load_records(path, USER_KEY_MAP, "users")
        except OSError as exc:
            return False, _os_error_message(exc)
        except ValueError as exc:
            return False, f"Invalid import file: {exc}"
        added, failed = 0, []
        for index, record in enumerate(records, start=1):
            raw_password = record.get("password")
            password = str(raw_password) if raw_password not in (None, "") else DEFAULT_IMPORT_PASSWORD
            sid = _text(record.get("student_id"))
            ok, message = user_service.register_user(
                student_id=sid,
                name=_text(record.get("name")),
                password=password,
                tel=_opt(record.get("tel")),
            )
            if ok:
                added += 1
                if _text(record.get("is_admin")).lower() in ("1", "true", "yes", "y"):
                    user_service.set_user_role(sid, True)
            else:
                failed.append(f"record {index}: {message}")
        return True, self._summary("users", added, failed)


data_io_service = DataIOService()
