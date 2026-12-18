"""Import and export of users and books in JSON and CSV formats."""
import csv
import json
import os
from datetime import datetime

from config import settings
from services.book_service import book_service
from services.user_service import user_service
from utils.database import db_manager
from utils.encrypt import encryptor
from utils.errors import DatabaseError
from utils.logger import log_error, log_operation
from utils.validators import validator

BOOK_ALIASES = {
    "bookname": "BookName", "book_name": "BookName", "title": "BookName",
    "bookid": "BookId", "book_id": "BookId", "id": "BookId", "isbn": "BookId",
    "auth": "Auth", "author": "Auth",
    "category": "Category",
    "publisher": "Publisher",
    "publishtime": "PublishTime", "publish_time": "PublishTime",
    "publicationtime": "PublishTime", "publishdate": "PublishTime",
    "numstorage": "NumStorage", "num_storage": "NumStorage",
    "stock": "NumStorage", "quantity": "NumStorage",
}

USER_ALIASES = {
    "studentid": "StudentId", "student_id": "StudentId",
    "name": "Name",
    "password": "Password",
    "isadmin": "IsAdmin", "is_admin": "IsAdmin", "admin": "IsAdmin",
    "tel": "tel", "phone": "tel", "contact": "tel",
}

USER_EXPORT_FIELDS = ["StudentId", "Name", "IsAdmin", "tel", "CreateTime"]


def default_export_path(kind, extension):
    stamp = datetime.now().strftime("%Y%m%d_%H%M%S")
    return os.path.join(settings.FILE_PATHS["data_dir"], f"{kind}_export_{stamp}.{extension}")


def describe_error(exc) -> str:
    if isinstance(exc, FileNotFoundError):
        return "file not found"
    if isinstance(exc, PermissionError):
        return "permission denied"
    return "file operation failed or data is invalid"


class DataService:
    """Exports user (CSV, no passwords) and book (JSON) data; imports JSON or CSV files."""

    def export_users_csv(self, path=None):
        """Export users to CSV. Returns (success, message)."""
        target = path or default_export_path("users", "csv")
        try:
            rows = db_manager.execute_query(
                "SELECT StudentId, Name, IsAdmin, tel, CreateTime FROM user ORDER BY StudentId")
            directory = os.path.dirname(os.path.abspath(target))
            os.makedirs(directory, exist_ok=True)
            with open(target, "w", newline="", encoding="utf-8-sig") as handle:
                writer = csv.DictWriter(handle, fieldnames=USER_EXPORT_FIELDS)
                writer.writeheader()
                for row in rows:
                    writer.writerow(row)
        except (OSError, DatabaseError) as exc:
            log_error("EXPORT_USERS", str(exc))
            return False, f"Export failed: {describe_error(exc)}."
        log_operation("EXPORT_USERS", "admin", f"{len(rows)} users to {target}")
        return True, f"Exported {len(rows)} user(s) to {target}."

    def export_books_json(self, path=None):
        """Export books to JSON. Returns (success, message)."""
        target = path or default_export_path("books", "json")
        try:
            rows = db_manager.execute_query(
                "SELECT BookName, BookId, Auth, Category, Publisher, PublishTime, NumStorage, "
                "NumCanBorrow, NumBookinged FROM book ORDER BY BookId")
            os.makedirs(os.path.dirname(os.path.abspath(target)), exist_ok=True)
            with open(target, "w", encoding="utf-8") as handle:
                json.dump(rows, handle, ensure_ascii=False, indent=2)
        except (OSError, DatabaseError, TypeError) as exc:
            log_error("EXPORT_BOOKS", str(exc))
            return False, f"Export failed: {describe_error(exc)}."
        log_operation("EXPORT_BOOKS", "admin", f"{len(rows)} books to {target}")
        return True, f"Exported {len(rows)} book(s) to {target}."

    @staticmethod
    def _read_records(path, key):
        extension = os.path.splitext(path)[1].lower()
        if extension == ".json":
            with open(path, "r", encoding="utf-8-sig") as handle:
                data = json.load(handle)
            if isinstance(data, dict):
                data = data.get(key, data.get("records"))
            if not isinstance(data, list):
                raise ValueError("JSON file must contain a list of records")
            return data
        if extension == ".csv":
            with open(path, "r", newline="", encoding="utf-8-sig") as handle:
                return list(csv.DictReader(handle))
        raise ValueError("Unsupported file type. Use a .json or .csv file.")

    @staticmethod
    def _normalise(record, aliases):
        result = {}
        for key, value in record.items():
            if key is None:
                continue
            canonical = aliases.get(str(key).strip().lower().replace(" ", ""))
            if canonical:
                result[canonical] = "" if value is None else str(value).strip()
        return result

    def import_books(self, path):
        """Import books from JSON or CSV. Returns (success, summary)."""
        try:
            records = self._read_records(path, "books")
        except (OSError, ValueError, UnicodeDecodeError, csv.Error) as exc:
            log_error("IMPORT_BOOKS", str(exc))
            return False, f"Import failed: {describe_error(exc)} ({exc})."
        imported, errors = 0, []
        for index, raw in enumerate(records, start=1):
            if not isinstance(raw, dict):
                errors.append(f"Record {index}: not an object")
                continue
            rec = self._normalise(raw, BOOK_ALIASES)
            ok, message = book_service.add_book(
                rec.get("BookName", ""), rec.get("BookId", ""), rec.get("Auth", ""),
                rec.get("Category") or None, rec.get("Publisher") or None,
                rec.get("PublishTime") or None, rec.get("NumStorage") or 0)
            if ok:
                imported += 1
            else:
                errors.append(f"Record {index}: {message}")
        log_operation("IMPORT_BOOKS", "admin", f"imported={imported} failed={len(errors)}")
        return True, self._summary("book", len(records), imported, errors)

    def import_users(self, path):
        """Import users from JSON or CSV. Returns (success, summary)."""
        try:
            records = self._read_records(path, "users")
        except (OSError, ValueError, UnicodeDecodeError, csv.Error) as exc:
            log_error("IMPORT_USERS", str(exc))
            return False, f"Import failed: {describe_error(exc)} ({exc})."
        imported, errors = 0, []
        for index, raw in enumerate(records, start=1):
            if not isinstance(raw, dict):
                errors.append(f"Record {index}: not an object")
                continue
            rec = self._normalise(raw, USER_ALIASES)
            sid = validator.clean(rec.get("StudentId"))
            ok, message = validator.validate_student_id(sid)
            if not ok:
                errors.append(f"Record {index}: {message}")
                continue
            ok, message = validator.validate_name(rec.get("Name", ""))
            if not ok:
                errors.append(f"Record {index}: {message}")
                continue
            password = rec.get("Password", "")
            if encryptor.is_md5_hash(password):
                password_hash = password.lower()
            else:
                ok, message = validator.validate_password(password)
                if not ok:
                    errors.append(f"Record {index}: {message}")
                    continue
                password_hash = encryptor.md5_hash(password)
            ok, message = validator.validate_contact(rec.get("tel", ""))
            if not ok:
                errors.append(f"Record {index}: {message}")
                continue
            if user_service.get_user_by_id(sid) is not None:
                errors.append(f"Record {index}: user {sid} already exists (skipped)")
                continue
            is_admin = str(rec.get("IsAdmin", "")).lower() in ("1", "true", "yes", "y", "admin")
            ok, message = user_service.import_user_record(
                sid, rec["Name"], password_hash, is_admin, rec.get("tel", ""))
            if ok:
                imported += 1
            else:
                errors.append(f"Record {index}: {message}")
        log_operation("IMPORT_USERS", "admin", f"imported={imported} failed={len(errors)}")
        return True, self._summary("user", len(records), imported, errors)

    @staticmethod
    def _summary(kind, total, imported, errors):
        lines = [f"Import finished: {imported} of {total} {kind} record(s) imported, "
                 f"{len(errors)} skipped or failed."]
        for item in errors[:5]:
            lines.append(f"  - {item}")
        if len(errors) > 5:
            lines.append(f"  ... and {len(errors) - 5} more")
        return "\n".join(lines)


data_service = DataService()
