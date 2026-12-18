"""Batch import and export of users and books (JSON and CSV)."""
import csv
import json
import os
import re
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
    "publishtime": "publish_time", "publishdate": "publish_time",
    "numstorage": "num_storage", "stock": "num_storage", "quantity": "num_storage",
}

USER_ALIASES = {
    "studentid": "student_id", "id": "student_id",
    "name": "name",
    "password": "password",
    "tel": "tel", "contact": "tel", "phone": "tel",
    "isadmin": "is_admin", "admin": "is_admin",
}


def _norm_key(key):
    return re.sub(r"[^a-z0-9]", "", str(key).lower())


def _normalize(record, aliases):
    result = {}
    for key, value in record.items():
        target = aliases.get(_norm_key(key))
        if target and target not in result:
            result[target] = "" if value is None else str(value).strip()
    return result


def _load_records(path):
    """Read a JSON or CSV file into a list of dictionaries. Raises on errors."""
    ext = os.path.splitext(path)[1].lower()
    if ext == ".json":
        with open(path, "r", encoding="utf-8") as fh:
            data = json.load(fh)
        if isinstance(data, dict):
            for key in ("books", "users", "records", "data"):
                if isinstance(data.get(key), list):
                    data = data[key]
                    break
            else:
                raise ValueError("JSON file must contain a list of records.")
        if not isinstance(data, list):
            raise ValueError("JSON file must contain a list of records.")
        return [r for r in data if isinstance(r, dict)]
    if ext == ".csv":
        with open(path, "r", encoding="utf-8-sig", newline="") as fh:
            return list(csv.DictReader(fh))
    raise ValueError("Unsupported file format. Use a .json or .csv file.")


def _is_truthy(value):
    return str(value).strip().lower() in ("1", "true", "yes", "y", "admin")


class DataIOService:
    """Import and export operations. All file errors are reported as (False, message)."""

    @staticmethod
    def _default_path(name, ext):
        os.makedirs(FILE_PATHS["export_dir"], exist_ok=True)
        stamp = datetime.now().strftime("%Y%m%d_%H%M%S")
        return os.path.join(FILE_PATHS["export_dir"], f"{name}_{stamp}.{ext}")

    def export_users_csv(self, path=None):
        """Export user data (without password hashes) as CSV. Returns the path or None."""
        target = path or self._default_path("users", "csv")
        try:
            users = user_service.get_all_users()
            os.makedirs(os.path.dirname(os.path.abspath(target)), exist_ok=True)
            with open(target, "w", newline="", encoding="utf-8") as fh:
                writer = csv.writer(fh)
                writer.writerow(["StudentId", "Name", "IsAdmin", "tel", "CreateTime", "UpdateTime"])
                for user in users:
                    writer.writerow([user.student_id, user.name, user.is_admin, user.tel or "",
                                     user.create_time or "", user.update_time or ""])
        except (OSError, csv.Error) as exc:
            log_error("export_users", str(exc))
            return None
        log_operation("EXPORT_USERS", auth_service.actor_id(), f"Exported users to {target}")
        return target

    def export_books_json(self, path=None):
        """Export book data as JSON. Returns the path or None."""
        target = path or self._default_path("books", "json")
        try:
            books = book_service.get_all_books()
            payload = [
                {
                    "BookName": b.book_name, "BookId": b.book_id, "Auth": b.author,
                    "Category": b.category or "", "Publisher": b.publisher or "",
                    "PublishTime": b.publish_time or "", "NumStorage": b.num_storage,
                    "NumCanBorrow": b.num_can_borrow, "NumBookinged": b.num_booking,
                }
                for b in books
            ]
            os.makedirs(os.path.dirname(os.path.abspath(target)), exist_ok=True)
            with open(target, "w", encoding="utf-8") as fh:
                json.dump(payload, fh, indent=2, ensure_ascii=False)
        except OSError as exc:
            log_error("export_books", str(exc))
            return None
        log_operation("EXPORT_BOOKS", auth_service.actor_id(), f"Exported books to {target}")
        return target

    @staticmethod
    def _read_error(path, exc):
        if isinstance(exc, FileNotFoundError):
            return f"File not found: {path}"
        if isinstance(exc, PermissionError):
            return f"Permission denied when reading: {path}"
        if isinstance(exc, UnicodeDecodeError):
            return "The file is not valid UTF-8 text."
        if isinstance(exc, json.JSONDecodeError):
            return f"Invalid JSON content (line {exc.lineno})."
        if isinstance(exc, csv.Error):
            return f"Invalid CSV content: {exc}"
        return str(exc)

    def import_books(self, path):
        """Import books from a JSON or CSV file. Returns (success, message)."""
        try:
            records = _load_records(path)
        except (OSError, ValueError, UnicodeDecodeError, csv.Error) as exc:
            log_error("import_books", str(exc))
            return False, self._read_error(path, exc)
        if not records:
            return False, "No records were found in the file."
        added, failed, errors = 0, 0, []
        for index, raw in enumerate(records, start=1):
            rec = _normalize(raw, BOOK_ALIASES)
            try:
                stock = int(float(rec.get("num_storage") or "0"))
            except ValueError:
                failed += 1
                errors.append(f"record {index}: invalid stock quantity")
                continue
            ok, msg = book_service.add_book(
                rec.get("book_name", ""), rec.get("book_id", ""), rec.get("auth", ""),
                rec.get("category") or None, rec.get("publisher") or None,
                rec.get("publish_time") or None, stock,
            )
            if ok:
                added += 1
            else:
                failed += 1
                errors.append(f"record {index}: {msg}")
        summary = f"Book import finished: {added} added, {failed} failed."
        if errors:
            summary += " First errors: " + "; ".join(errors[:3])
        log_operation("IMPORT_BOOKS", auth_service.actor_id(), f"{path}: {added} added, {failed} failed")
        return failed == 0, summary

    def import_users(self, path):
        """Import users from a JSON or CSV file. Columns: student_id, name, password, tel, is_admin."""
        try:
            records = _load_records(path)
        except (OSError, ValueError, UnicodeDecodeError, csv.Error) as exc:
            log_error("import_users", str(exc))
            return False, self._read_error(path, exc)
        if not records:
            return False, "No records were found in the file."
        added, failed, errors = 0, 0, []
        for index, raw in enumerate(records, start=1):
            rec = _normalize(raw, USER_ALIASES)
            ok, msg = user_service.register_user(
                rec.get("student_id", ""), rec.get("name", ""), rec.get("password", ""), rec.get("tel") or None
            )
            if ok and _is_truthy(rec.get("is_admin", "")):
                user_service.set_admin_flag(rec.get("student_id", ""), True)
            if ok:
                added += 1
            else:
                failed += 1
                errors.append(f"record {index}: {msg}")
        summary = f"User import finished: {added} added, {failed} failed."
        if errors:
            summary += " First errors: " + "; ".join(errors[:3])
        log_operation("IMPORT_USERS", auth_service.actor_id(), f"{path}: {added} added, {failed} failed")
        return failed == 0, summary


data_io_service = DataIOService()
