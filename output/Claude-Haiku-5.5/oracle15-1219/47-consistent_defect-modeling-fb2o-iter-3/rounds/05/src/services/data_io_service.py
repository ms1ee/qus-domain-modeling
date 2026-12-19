"""Data import and export in JSON and CSV formats."""
import csv
import json
import os
from datetime import datetime

from config.settings import FILE_PATHS, ensure_directories
from services.auth_service import auth_service
from services.book_service import book_service
from services.user_service import user_service
from utils.database import DatabaseError, db_manager
from utils.logger import log_error, log_operation

USER_EXPORT_FIELDS = ["StudentId", "Name", "IsAdmin", "tel", "CreateTime", "UpdateTime"]
BOOK_EXPORT_FIELDS = ["BookName", "BookId", "Auth", "Category", "Publisher", "PublishTime",
                      "NumStorage", "NumCanBorrow", "NumBookinged", "CreateTime", "UpdateTime"]


def _normalize_key(key: str) -> str:
    return key.replace("_", "").replace(" ", "").lower()


def _normalize_record(record: dict) -> dict:
    return {_normalize_key(k): v for k, v in record.items() if isinstance(k, str)}


def _text(record: dict, key: str):
    value = record.get(key)
    if value is None:
        return None
    text = str(value).strip()
    return text or None


def _truthy(value) -> bool:
    return str(value).strip().lower() in ("1", "true", "yes", "y", "admin")


class DataIOService:
    """Exports user and book data, and imports JSON/CSV files."""

    @staticmethod
    def _default_path(prefix: str, extension: str) -> str:
        stamp = datetime.now().strftime("%Y%m%d_%H%M%S")
        return os.path.join(FILE_PATHS["export_dir"], f"{prefix}_{stamp}.{extension}")

    def export_users_csv(self, file_path=None):
        """Export user accounts to CSV (passwords are not exported). Returns path or None."""
        try:
            ensure_directories()
            rows = db_manager.execute_query(
                "SELECT StudentId, Name, IsAdmin, tel, CreateTime, UpdateTime FROM user ORDER BY StudentId"
            )
            path = file_path or self._default_path("users", "csv")
            with open(path, "w", newline="", encoding="utf-8-sig") as handle:
                writer = csv.DictWriter(handle, fieldnames=USER_EXPORT_FIELDS, extrasaction="ignore")
                writer.writeheader()
                for row in rows:
                    writer.writerow(row)
            log_operation("export_users", auth_service.operator_id(), f"exported {len(rows)} users to {path}")
            return path
        except (DatabaseError, OSError) as exc:
            log_error("export_users", str(exc))
            return None

    def export_books_json(self, file_path=None):
        """Export book data to JSON. Returns path or None."""
        try:
            ensure_directories()
            rows = db_manager.execute_query("SELECT * FROM book ORDER BY BookId")
            records = [{k: row.get(k) for k in BOOK_EXPORT_FIELDS} for row in rows]
            path = file_path or self._default_path("books", "json")
            with open(path, "w", encoding="utf-8") as handle:
                json.dump(records, handle, ensure_ascii=False, indent=2)
            log_operation("export_books", auth_service.operator_id(), f"exported {len(records)} books to {path}")
            return path
        except (DatabaseError, OSError, TypeError, ValueError) as exc:
            log_error("export_books", str(exc))
            return None

    def _load_json(self, path: str) -> list:
        with open(path, "r", encoding="utf-8") as handle:
            data = json.load(handle)
        items = []
        if isinstance(data, dict):
            for record in data.get("users", []) or []:
                items.append(("user", _normalize_record(record)))
            for record in data.get("books", []) or []:
                items.append(("book", _normalize_record(record)))
            return items
        if isinstance(data, list):
            for record in data:
                if isinstance(record, dict):
                    items.append((self._classify(record), _normalize_record(record)))
        return items

    def _load_csv(self, path: str) -> list:
        items = []
        with open(path, "r", encoding="utf-8-sig", newline="") as handle:
            for record in csv.DictReader(handle):
                normalized = _normalize_record(record)
                items.append((self._classify(normalized), normalized))
        return items

    @staticmethod
    def _classify(record: dict) -> str:
        keys = {_normalize_key(k) for k in record}
        if "studentid" in keys:
            return "user"
        return "book"

    def _import_user(self, record: dict):
        sid = _text(record, "studentid")
        name = _text(record, "name")
        password = _text(record, "password")
        if not password:
            return False, f"user {sid or '?'}: password is missing"
        ok, message = user_service.register_user(sid, name, password, _text(record, "tel"))
        if not ok:
            return False, f"user {sid or '?'}: {message}"
        if _truthy(record.get("isadmin", "")) and sid:
            user_service.set_admin_role(sid, True)
        return True, message

    def _import_book(self, record: dict):
        bid = _text(record, "bookid")
        ok, message = book_service.add_book(
            book_name=_text(record, "bookname"),
            book_id=bid,
            auth=_text(record, "auth") or _text(record, "author"),
            category=_text(record, "category"),
            publisher=_text(record, "publisher"),
            publish_time=_text(record, "publishtime"),
            num_storage=_text(record, "numstorage") or "0",
        )
        if not ok:
            return False, f"book {bid or '?'}: {message}"
        return True, message

    def import_data_file(self, file_path):
        """Import users and/or books from a .json or .csv file. Returns (bool, message)."""
        path = "" if file_path is None else str(file_path).strip().strip('"')
        try:
            if not path or not os.path.isfile(path):
                return False, "File not found. Check the path and try again."
            extension = os.path.splitext(path)[1].lower()
            if extension == ".json":
                items = self._load_json(path)
            elif extension == ".csv":
                items = self._load_csv(path)
            else:
                return False, "Unsupported file type. Please use a .json or .csv file."
        except FileNotFoundError:
            return False, "File not found. Check the path and try again."
        except PermissionError:
            return False, "Permission denied while reading the file."
        except json.JSONDecodeError:
            return False, "Invalid JSON format in the file."
        except (UnicodeDecodeError, csv.Error) as exc:
            log_error("import_data", str(exc))
            return False, "The file could not be parsed. Check its encoding and format."
        except OSError as exc:
            log_error("import_data", str(exc))
            return False, "The file could not be read."

        counters = {"user": [0, 0], "book": [0, 0]}  # [imported, skipped]
        errors = []
        for kind, record in items:
            if kind == "user":
                ok, message = self._import_user(record)
            else:
                ok, message = self._import_book(record)
            if ok:
                counters[kind][0] += 1
            else:
                counters[kind][1] += 1
                if len(errors) < 5:
                    errors.append(message)

        summary = (f"Import finished: {counters['user'][0]} user(s) imported, "
                   f"{counters['user'][1]} skipped; {counters['book'][0]} book(s) imported, "
                   f"{counters['book'][1]} skipped.")
        log_operation("import_data", auth_service.operator_id(), f"file={path} {summary}")
        if errors:
            summary += " Examples of skipped records: " + "; ".join(errors)
        return True, summary


data_io_service = DataIOService()
