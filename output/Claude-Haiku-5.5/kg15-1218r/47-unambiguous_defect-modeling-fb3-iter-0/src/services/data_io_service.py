"""Batch import/export of users (CSV) and books (JSON), plus JSON/CSV import."""

import csv
import json
import os
from datetime import datetime

from config.settings import FILE_PATHS
from services.auth_service import auth_service
from services.book_service import book_service
from services.user_service import user_service
from utils.logger import log_error, log_operation

BOOK_KEYS = {
    "book_name": ("book_name", "bookname", "title", "name"),
    "book_id": ("book_id", "bookid", "id", "isbn"),
    "auth": ("auth", "author"),
    "category": ("category", "categories"),
    "publisher": ("publisher",),
    "publish_time": ("publish_time", "publishtime", "publication_time", "publicationtime",
                     "publication_date", "publishdate", "publish_date"),
    "num_storage": ("num_storage", "numstorage", "stock", "stock_quantity", "stockquantity", "quantity"),
}

USER_KEYS = {
    "student_id": ("student_id", "studentid", "id"),
    "name": ("name",),
    "password": ("password",),
    "tel": ("tel", "contact", "phone", "email"),
}


def _actor():
    return auth_service.current_student_id() or "system"


def _normalize(record):
    return {str(k).strip().lower().replace(" ", "_"): v for k, v in record.items() if k is not None}


def _pick(record, names):
    for name in names:
        value = record.get(name)
        if value is not None and str(value).strip() != "":
            return str(value).strip()
    return None


def _os_error_message(exc):
    if isinstance(exc, FileNotFoundError):
        return "The target folder does not exist."
    if isinstance(exc, PermissionError):
        return "Permission denied while writing the file."
    return "The file could not be written."


class DataIOService:
    @staticmethod
    def _default_path(kind, extension):
        stamp = datetime.now().strftime("%Y%m%d_%H%M%S")
        return os.path.join(FILE_PATHS["export_dir"], f"{kind}_{stamp}.{extension}")

    def export_users_csv(self, path=None):
        """Export user data (without password hashes) as CSV. Returns the path or None."""
        path = path or self._default_path("users", "csv")
        users = user_service.get_all_users()
        try:
            os.makedirs(os.path.dirname(os.path.abspath(path)), exist_ok=True)
            with open(path, "w", newline="", encoding="utf-8-sig") as handle:
                writer = csv.writer(handle)
                writer.writerow(["StudentId", "Name", "IsAdmin", "tel", "CreateTime"])
                for user in users:
                    writer.writerow([user.student_id, user.name, user.is_admin,
                                     user.tel or "", user.create_time or ""])
        except OSError as exc:
            log_error("export_users", f"{path}: {exc}")
            print(_os_error_message(exc))
            return None
        log_operation("EXPORT", _actor(), f"{len(users)} user(s) exported to {path}")
        return path

    def export_books_json(self, path=None):
        """Export book data as JSON. Returns the path or None."""
        path = path or self._default_path("books", "json")
        books = book_service.search_books()
        records = [
            {
                "book_name": b.book_name,
                "book_id": b.book_id,
                "auth": b.auth,
                "category": b.category,
                "publisher": b.publisher,
                "publish_time": b.publish_time,
                "num_storage": b.num_storage,
            }
            for b in books
        ]
        try:
            os.makedirs(os.path.dirname(os.path.abspath(path)), exist_ok=True)
            with open(path, "w", encoding="utf-8") as handle:
                json.dump({"books": records}, handle, ensure_ascii=False, indent=2)
        except OSError as exc:
            log_error("export_books", f"{path}: {exc}")
            print(_os_error_message(exc))
            return None
        log_operation("EXPORT", _actor(), f"{len(records)} book(s) exported to {path}")
        return path

    def _load_records(self, path, collection_key):
        if not path:
            return None, "No file path was provided."
        extension = os.path.splitext(path)[1].lower()
        try:
            if extension == ".json":
                with open(path, "r", encoding="utf-8") as handle:
                    data = json.load(handle)
                if isinstance(data, dict):
                    data = data.get(collection_key, [])
                if not isinstance(data, list):
                    return None, f"The JSON file must contain a list or a '{collection_key}' list."
                records = [r for r in data if isinstance(r, dict)]
            elif extension == ".csv":
                with open(path, "r", encoding="utf-8-sig", newline="") as handle:
                    records = list(csv.DictReader(handle))
            else:
                return None, "Unsupported file type. Please use a .json or .csv file."
        except FileNotFoundError:
            return None, f"File not found: {path}"
        except PermissionError:
            return None, "Permission denied while reading the file."
        except json.JSONDecodeError:
            return None, "The JSON file is malformed."
        except UnicodeDecodeError:
            return None, "The file must be UTF-8 encoded."
        except (OSError, csv.Error) as exc:
            log_error("import_read", f"{path}: {exc}")
            return None, "The file could not be read."
        return [_normalize(r) for r in records], None

    def import_books(self, path):
        records, error = self._load_records(path, "books")
        if error:
            return False, error
        if not records:
            return False, "The file contains no book records."
        imported = 0
        problems = []
        for index, record in enumerate(records, start=1):
            ok, message = book_service.add_book(
                _pick(record, BOOK_KEYS["book_name"]) or "",
                _pick(record, BOOK_KEYS["book_id"]) or "",
                _pick(record, BOOK_KEYS["auth"]) or "",
                _pick(record, BOOK_KEYS["category"]),
                _pick(record, BOOK_KEYS["publisher"]),
                _pick(record, BOOK_KEYS["publish_time"]),
                _pick(record, BOOK_KEYS["num_storage"]) or "0",
            )
            if ok:
                imported += 1
            else:
                problems.append(f"record {index}: {message}")
        summary = f"Imported {imported} of {len(records)} book record(s)."
        if problems:
            summary += f" {len(problems)} rejected. First issues: " + " | ".join(problems[:3])
        log_operation("IMPORT", _actor(), f"books from {path}: {imported} imported")
        return imported > 0, summary

    def import_users(self, path):
        records, error = self._load_records(path, "users")
        if error:
            return False, error
        if not records:
            return False, "The file contains no user records."
        imported = 0
        problems = []
        for index, record in enumerate(records, start=1):
            ok, message = user_service.register_user(
                _pick(record, USER_KEYS["student_id"]) or "",
                _pick(record, USER_KEYS["name"]) or "",
                _pick(record, USER_KEYS["password"]) or "",
                _pick(record, USER_KEYS["tel"]),
            )
            if ok:
                imported += 1
            else:
                problems.append(f"record {index}: {message}")
        summary = f"Imported {imported} of {len(records)} user record(s)."
        if problems:
            summary += f" {len(problems)} rejected. First issues: " + " | ".join(problems[:3])
        log_operation("IMPORT", _actor(), f"users from {path}: {imported} imported")
        return imported > 0, summary


data_io_service = DataIOService()
