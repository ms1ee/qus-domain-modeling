"""Data import and export in JSON and CSV formats."""
import csv
import json
import os
from datetime import datetime

from config.settings import FILE_PATHS
from services.book_service import book_service
from services.common import clean, current_actor
from services.user_service import user_service
from utils.logger import log_error, log_operation

USER_EXPORT_FIELDS = ("StudentId", "Name", "IsAdmin", "tel")
BOOK_EXPORT_FIELDS = ("BookId", "BookName", "Auth", "Category", "Publisher", "PublishTime", "NumStorage")

BOOK_KEY_MAP = {
    "bookid": "book_id", "id": "book_id",
    "bookname": "book_name", "title": "book_name",
    "auth": "author", "author": "author",
    "category": "category",
    "publisher": "publisher",
    "publishtime": "publish_time", "publishdate": "publish_time",
    "numstorage": "num_storage", "stock": "num_storage", "quantity": "num_storage",
}
USER_KEY_MAP = {
    "studentid": "student_id", "id": "student_id",
    "name": "name",
    "password": "password",
    "tel": "tel", "contact": "tel",
    "isadmin": "is_admin", "admin": "is_admin",
}


def _normalize(record, key_map) -> dict:
    """Map flexible column names (case/underscore insensitive) to canonical keys."""
    result = {}
    for key, value in record.items():
        if key is None:
            continue
        canonical = key_map.get(str(key).strip().lower().replace("_", "").replace(" ", ""))
        if canonical:
            result[canonical] = "" if value is None else str(value).strip()
    return result


def _is_truthy(value) -> bool:
    return str(value).strip().lower() in ("1", "true", "yes", "y", "admin")


class DataIOService:
    """Exports user and book data, and imports them from JSON or CSV files."""

    @staticmethod
    def _default_path(prefix, extension):
        os.makedirs(FILE_PATHS["export_dir"], exist_ok=True)
        stamp = datetime.now().strftime("%Y%m%d_%H%M%S")
        return os.path.join(FILE_PATHS["export_dir"], f"{prefix}_{stamp}.{extension}")

    def export_users_csv(self, path=None):
        """Export users to CSV (password hashes are never exported). Returns path or None."""
        target = None
        try:
            users = user_service.get_all_users()
            target = clean(path) or self._default_path("users", "csv")
            with open(target, "w", newline="", encoding="utf-8-sig") as handle:
                writer = csv.DictWriter(handle, fieldnames=USER_EXPORT_FIELDS)
                writer.writeheader()
                for user in users:
                    writer.writerow({
                        "StudentId": user.student_id,
                        "Name": user.name,
                        "IsAdmin": user.is_admin,
                        "tel": user.tel or "",
                    })
        except PermissionError as exc:
            log_error("EXPORT_USERS", f"permission denied: {exc}")
            return None
        except FileNotFoundError as exc:
            log_error("EXPORT_USERS", f"directory not found: {exc}")
            return None
        except OSError as exc:
            log_error("EXPORT_USERS", f"export failed: {exc}")
            return None
        log_operation("EXPORT_USERS", current_actor(), f"exported {len(users)} users to {target}")
        return target

    def export_books_json(self, path=None):
        """Export books to JSON. Returns the file path or None."""
        target = None
        try:
            books = book_service.get_all_books()
            records = [
                {
                    "BookId": b.book_id,
                    "BookName": b.book_name,
                    "Auth": b.author,
                    "Category": b.category,
                    "Publisher": b.publisher,
                    "PublishTime": b.publish_time,
                    "NumStorage": b.num_storage,
                }
                for b in books
            ]
            target = clean(path) or self._default_path("books", "json")
            with open(target, "w", encoding="utf-8") as handle:
                json.dump(records, handle, ensure_ascii=False, indent=2)
        except PermissionError as exc:
            log_error("EXPORT_BOOKS", f"permission denied: {exc}")
            return None
        except FileNotFoundError as exc:
            log_error("EXPORT_BOOKS", f"directory not found: {exc}")
            return None
        except OSError as exc:
            log_error("EXPORT_BOOKS", f"export failed: {exc}")
            return None
        log_operation("EXPORT_BOOKS", current_actor(), f"exported {len(records)} books to {target}")
        return target

    def _read_records(self, path):
        """Read JSON (list of objects) or CSV records. Returns None on any failure."""
        if not path:
            return None
        try:
            extension = os.path.splitext(path)[1].lower()
            if extension == ".json":
                with open(path, "r", encoding="utf-8") as handle:
                    data = json.load(handle)
                if isinstance(data, dict):
                    data = next((value for value in data.values() if isinstance(value, list)), [])
                if not isinstance(data, list):
                    raise ValueError("JSON root must be a list of records")
                return [item for item in data if isinstance(item, dict)]
            if extension == ".csv":
                with open(path, "r", newline="", encoding="utf-8-sig") as handle:
                    return list(csv.DictReader(handle))
            log_error("IMPORT", f"unsupported file type: {path}")
            return None
        except FileNotFoundError as exc:
            log_error("IMPORT", f"file not found: {exc}")
        except PermissionError as exc:
            log_error("IMPORT", f"permission denied: {exc}")
        except (ValueError, UnicodeDecodeError, OSError) as exc:
            log_error("IMPORT", f"cannot parse {path}: {exc}")
        return None

    def import_books(self, path):
        records = self._read_records(clean(path))
        if records is None:
            return False, "The file could not be read. Check the path and format (.json or .csv)."
        added = skipped = 0
        for raw in records:
            rec = _normalize(raw, BOOK_KEY_MAP)
            ok, _ = book_service.add_book(
                rec.get("book_name", ""),
                rec.get("book_id", ""),
                rec.get("author", ""),
                rec.get("category") or None,
                rec.get("publisher") or None,
                rec.get("publish_time") or None,
                rec.get("num_storage") or 0,
            )
            if ok:
                added += 1
            else:
                skipped += 1
        log_operation("IMPORT_BOOKS", current_actor(), f"{added} added, {skipped} skipped from {path}")
        return True, f"Import finished: {added} book(s) added, {skipped} skipped or invalid."

    def import_users(self, path):
        records = self._read_records(clean(path))
        if records is None:
            return False, "The file could not be read. Check the path and format (.json or .csv)."
        added = skipped = 0
        for raw in records:
            rec = _normalize(raw, USER_KEY_MAP)
            sid = rec.get("student_id", "")
            ok, _ = user_service.register_user(sid, rec.get("name", ""), rec.get("password", ""),
                                               rec.get("tel") or None)
            if ok:
                added += 1
                if _is_truthy(rec.get("is_admin", "")):
                    user_service.set_user_role(sid, True)
            else:
                skipped += 1
        log_operation("IMPORT_USERS", current_actor(), f"{added} added, {skipped} skipped from {path}")
        return True, f"Import finished: {added} user(s) added, {skipped} skipped or invalid."


data_io_service = DataIOService()
