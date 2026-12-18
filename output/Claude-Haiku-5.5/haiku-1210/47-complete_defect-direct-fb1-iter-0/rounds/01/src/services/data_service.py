"""Batch import and export of user and book data in JSON and CSV formats."""
import csv
import json
import os
import re
from datetime import datetime

from config.settings import FILE_PATHS
from services.auth_service import auth_service
from services.book_service import book_service
from services.user_service import user_service
from utils.database import db_manager
from utils.logger import log_error, log_operation

BOOK_EXPORT_COLUMNS = ["BookName", "BookId", "Auth", "Category", "Publisher", "PublishTime",
                       "NumStorage", "NumCanBorrow", "NumBookinged"]
USER_EXPORT_COLUMNS = ["StudentId", "Name", "IsAdmin", "tel", "CreateTime", "UpdateTime"]

BOOK_SELECT = "SELECT BookName, BookId, Auth, Category, Publisher, PublishTime, NumStorage, NumCanBorrow, NumBookinged FROM book ORDER BY BookId"
USER_SELECT = "SELECT StudentId, Name, IsAdmin, tel, CreateTime, UpdateTime FROM user ORDER BY StudentId"

BOOK_FIELD_ALIASES = {
    "bookname": "book_name", "title": "book_name", "name": "book_name",
    "bookid": "book_id", "id": "book_id", "isbn": "book_id",
    "auth": "auth", "author": "auth",
    "category": "category",
    "publisher": "publisher",
    "publishtime": "publish_time", "publicationtime": "publish_time", "publishdate": "publish_time",
    "numstorage": "num_storage", "stock": "num_storage", "quantity": "num_storage", "stockquantity": "num_storage",
}

USER_FIELD_ALIASES = {
    "studentid": "student_id", "id": "student_id", "studentnumber": "student_id",
    "name": "name", "fullname": "name",
    "password": "password",
    "tel": "tel", "contact": "tel", "phone": "tel", "email": "tel",
    "isadmin": "is_admin", "admin": "is_admin", "role": "is_admin",
}


def _norm(key):
    return re.sub(r"[^a-z0-9]", "", str(key).lower())


def _map_record(raw, aliases):
    data = {}
    for key, value in raw.items():
        field = aliases.get(_norm(key))
        if field is None or value is None:
            continue
        data[field] = str(value).strip()
    return data


def _to_bool(value):
    return str(value or "").strip().lower() in ("1", "true", "yes", "y", "admin", "administrator")


class DataService:
    """Import and export helpers. Export defaults to files under data/export."""

    # ----- reading -----------------------------------------------------------
    def _read_records(self, path):
        extension = os.path.splitext(path)[1].lower()
        with open(path, "r", encoding="utf-8-sig", newline="") as handle:
            if extension == ".json":
                data = json.load(handle)
                if isinstance(data, dict):
                    lists = [value for value in data.values() if isinstance(value, list)]
                    if not lists:
                        raise ValueError("The JSON object does not contain a list of records.")
                    data = lists[0]
                if not isinstance(data, list):
                    raise ValueError("The JSON file must contain a list of records.")
                return [item for item in data if isinstance(item, dict)]
            if extension == ".csv":
                return [dict(row) for row in csv.DictReader(handle)]
        raise ValueError("Unsupported file type. Use a .json or .csv file.")

    # ----- import ------------------------------------------------------------
    def import_books(self, path):
        try:
            records = self._read_records(path)
        except FileNotFoundError:
            return False, f"File not found: {path}"
        except PermissionError:
            return False, f"Permission denied when reading: {path}"
        except (OSError, ValueError, UnicodeDecodeError) as exc:
            log_error("import_books", str(exc))
            return False, f"Cannot read the file: {exc}"
        if not records:
            return False, "No records were found in the file."
        imported = 0
        errors = []
        for index, raw in enumerate(records, start=1):
            data = _map_record(raw, BOOK_FIELD_ALIASES)
            ok, message = book_service.add_book(
                book_name=data.get("book_name"),
                book_id=data.get("book_id"),
                auth=data.get("auth"),
                category=data.get("category"),
                publisher=data.get("publisher"),
                publish_time=data.get("publish_time"),
                num_storage=data.get("num_storage") or 0,
            )
            if ok:
                imported += 1
            else:
                errors.append(f"Record {index}: {message}")
        return self._summary("books", path, imported, errors)

    def import_users(self, path):
        try:
            records = self._read_records(path)
        except FileNotFoundError:
            return False, f"File not found: {path}"
        except PermissionError:
            return False, f"Permission denied when reading: {path}"
        except (OSError, ValueError, UnicodeDecodeError) as exc:
            log_error("import_users", str(exc))
            return False, f"Cannot read the file: {exc}"
        if not records:
            return False, "No records were found in the file."
        imported = 0
        errors = []
        for index, raw in enumerate(records, start=1):
            data = _map_record(raw, USER_FIELD_ALIASES)
            ok, message = user_service.register_user(
                data.get("student_id"), data.get("name"), data.get("password"), data.get("tel") or None)
            if ok and _to_bool(data.get("is_admin")):
                user_service.set_user_role(data.get("student_id"), True)
            if ok:
                imported += 1
            else:
                errors.append(f"Record {index}: {message}")
        return self._summary("users", path, imported, errors)

    @staticmethod
    def _summary(kind, path, imported, errors):
        log_operation("IMPORT", auth_service.current_student_id() or "system",
                      f"{path}: {imported} {kind} imported, {len(errors)} failed")
        summary = f"Imported {imported} {kind} record(s); {len(errors)} record(s) failed."
        if errors:
            summary += "\n" + "\n".join(errors[:10])
            if len(errors) > 10:
                summary += "\n..."
        return imported > 0, summary

    # ----- export ------------------------------------------------------------
    def _default_path(self, name, extension):
        os.makedirs(FILE_PATHS["export_dir"], exist_ok=True)
        return os.path.join(FILE_PATHS["export_dir"], f"{name}_{datetime.now():%Y%m%d_%H%M%S}.{extension}")

    def export_users_csv(self, path=None):
        """Export user data (without password hashes) as CSV."""
        rows = db_manager.execute_query(USER_SELECT)
        return self._write_csv(path or self._default_path("users", "csv"), USER_EXPORT_COLUMNS, rows)

    def export_books_json(self, path=None):
        """Export book data as JSON."""
        rows = db_manager.execute_query(BOOK_SELECT)
        return self._write_json(path or self._default_path("books", "json"), rows)

    def export_books_csv(self, path=None):
        rows = db_manager.execute_query(BOOK_SELECT)
        return self._write_csv(path or self._default_path("books", "csv"), BOOK_EXPORT_COLUMNS, rows)

    def _prepare(self, path):
        directory = os.path.dirname(path)
        if directory:
            os.makedirs(directory, exist_ok=True)

    def _write_csv(self, path, columns, rows):
        try:
            self._prepare(path)
            with open(path, "w", encoding="utf-8", newline="") as handle:
                writer = csv.DictWriter(handle, fieldnames=columns, extrasaction="ignore")
                writer.writeheader()
                writer.writerows(rows)
        except (OSError, ValueError) as exc:
            log_error("export_csv", str(exc))
            return False, f"Export failed: {exc}"
        log_operation("EXPORT", auth_service.current_student_id() or "system", f"Exported {len(rows)} rows to {path}")
        return True, f"Exported {len(rows)} record(s) to {path}"

    def _write_json(self, path, rows):
        try:
            self._prepare(path)
            with open(path, "w", encoding="utf-8") as handle:
                json.dump(rows, handle, ensure_ascii=False, indent=2, default=str)
        except (OSError, TypeError, ValueError) as exc:
            log_error("export_json", str(exc))
            return False, f"Export failed: {exc}"
        log_operation("EXPORT", auth_service.current_student_id() or "system", f"Exported {len(rows)} rows to {path}")
        return True, f"Exported {len(rows)} record(s) to {path}"


data_service = DataService()
