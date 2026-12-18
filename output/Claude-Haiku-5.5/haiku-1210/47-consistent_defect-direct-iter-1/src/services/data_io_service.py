"""Import and export of user and book data in JSON and CSV formats."""

import csv
import json
import os
from datetime import datetime

from config.settings import FILE_PATHS
from services.book_service import book_service
from services.user_service import user_service
from utils.database import db_manager
from utils.logger import get_current_operator, log_error, log_operation

USER_EXPORT_COLUMNS = ["StudentId", "Name", "IsAdmin", "tel", "CreateTime", "UpdateTime"]
BOOK_EXPORT_COLUMNS = [
    "BookName", "BookId", "Auth", "Category", "Publisher", "PublishTime",
    "NumStorage", "NumCanBorrow", "NumBookinged",
]

KEY_ALIASES = {
    "book_name": ("book_name", "BookName", "title"),
    "book_id": ("book_id", "BookId", "id"),
    "auth": ("auth", "Auth", "author"),
    "category": ("category", "Category"),
    "publisher": ("publisher", "Publisher"),
    "publish_time": ("publish_time", "PublishTime"),
    "num_storage": ("num_storage", "NumStorage", "stock"),
    "student_id": ("student_id", "StudentId"),
    "name": ("name", "Name"),
    "password": ("password", "Password"),
    "tel": ("tel", "Tel", "contact"),
    "is_admin": ("is_admin", "IsAdmin"),
}


def _pick(record, field):
    for key in KEY_ALIASES[field]:
        if key in record:
            value = record[key]
            return None if value is None else str(value)
    return None


def _truthy(value):
    return value is not None and str(value).strip().lower() in ("1", "true", "yes", "y")


class DataIOService:
    @staticmethod
    def _default_path(name, extension):
        directory = FILE_PATHS["export_dir"]
        os.makedirs(directory, exist_ok=True)
        stamp = datetime.now().strftime("%Y%m%d_%H%M%S")
        return os.path.join(directory, f"{name}_{stamp}.{extension}")

    def export_users_csv(self, path=None):
        """Export users (without password hashes) as CSV. Returns the path or None."""
        try:
            rows = db_manager.execute_query(
                "SELECT StudentId, Name, IsAdmin, tel, CreateTime, UpdateTime FROM user ORDER BY StudentId"
            )
            target = path or self._default_path("users", "csv")
            with open(target, "w", newline="", encoding="utf-8-sig") as handle:
                writer = csv.DictWriter(handle, fieldnames=USER_EXPORT_COLUMNS)
                writer.writeheader()
                for row in rows:
                    writer.writerow({key: row.get(key) for key in USER_EXPORT_COLUMNS})
            log_operation("export_users", get_current_operator(), f"exported {len(rows)} users to {target}")
            return target
        except (OSError, csv.Error) as exc:
            log_error("export_users", str(exc))
            return None

    def export_books_json(self, path=None):
        """Export book data as JSON. Returns the path or None."""
        try:
            rows = db_manager.execute_query(
                "SELECT " + ", ".join(BOOK_EXPORT_COLUMNS) + " FROM book ORDER BY BookId"
            )
            target = path or self._default_path("books", "json")
            with open(target, "w", encoding="utf-8") as handle:
                json.dump(rows, handle, ensure_ascii=False, indent=2)
            log_operation("export_books", get_current_operator(), f"exported {len(rows)} books to {target}")
            return target
        except (OSError, TypeError, ValueError) as exc:
            log_error("export_books", str(exc))
            return None

    @staticmethod
    def _load_records(path, kind):
        """Read records from a JSON or CSV file. Returns (records, None) or (None, error)."""
        if not path or not os.path.isfile(path):
            return None, "File not found. Please check the path."
        extension = os.path.splitext(path)[1].lower()
        try:
            if extension == ".json":
                with open(path, "r", encoding="utf-8") as handle:
                    data = json.load(handle)
                if isinstance(data, dict):
                    data = data.get(kind, [])
                if not isinstance(data, list):
                    return None, f"JSON must contain a list of {kind} records."
            elif extension == ".csv":
                with open(path, "r", newline="", encoding="utf-8-sig") as handle:
                    data = list(csv.DictReader(handle))
            else:
                return None, "Unsupported file format. Use .json or .csv."
        except FileNotFoundError:
            return None, "File not found."
        except PermissionError:
            return None, "Permission denied while reading the file."
        except json.JSONDecodeError as exc:
            return None, f"Invalid JSON: {exc}"
        except (OSError, UnicodeDecodeError, csv.Error) as exc:
            log_error("import_read", str(exc))
            return None, "The file could not be read."
        return [record for record in data if isinstance(record, dict)], None

    def import_users(self, path):
        records, error = self._load_records(path, "users")
        if error:
            return False, error
        imported = 0
        problems = []
        for index, record in enumerate(records, start=1):
            sid = _pick(record, "student_id") or ""
            ok, message = user_service.register_user(
                sid,
                _pick(record, "name") or "",
                _pick(record, "password") or "",
                _pick(record, "tel") or None,
            )
            if ok:
                imported += 1
                if _truthy(_pick(record, "is_admin")):
                    user_service.set_user_role(sid.strip(), True)
            else:
                problems.append(f"record {index}: {message}")
        summary = f"Imported {imported} of {len(records)} user(s)."
        if problems:
            summary += " Problems: " + "; ".join(problems[:3])
        log_operation("import_users", get_current_operator(), f"{path}: {summary}")
        return imported > 0 or not records, summary

    def import_books(self, path):
        records, error = self._load_records(path, "books")
        if error:
            return False, error
        imported = 0
        problems = []
        for index, record in enumerate(records, start=1):
            ok, message = book_service.add_book(
                book_name=_pick(record, "book_name") or "",
                book_id=_pick(record, "book_id") or "",
                auth=_pick(record, "auth") or "",
                category=_pick(record, "category") or None,
                publisher=_pick(record, "publisher") or None,
                publish_time=_pick(record, "publish_time") or None,
                num_storage=_pick(record, "num_storage") or 0,
            )
            if ok:
                imported += 1
            else:
                problems.append(f"record {index}: {message}")
        summary = f"Imported {imported} of {len(records)} book(s)."
        if problems:
            summary += " Problems: " + "; ".join(problems[:3])
        log_operation("import_books", get_current_operator(), f"{path}: {summary}")
        return imported > 0 or not records, summary


data_io_service = DataIOService()
