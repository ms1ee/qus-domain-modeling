"""Import and export of user and book data in JSON and CSV formats."""
import csv
import json
import os
from datetime import datetime

from config.settings import FILE_PATHS
from services.book_service import book_service
from services.user_service import user_service
from utils.database import db_manager
from utils.logger import log_error, log_operation

USER_ALIASES = {
    "studentid": "student_id", "id": "student_id",
    "name": "name",
    "password": "password",
    "isadmin": "is_admin", "admin": "is_admin",
    "tel": "tel", "phone": "tel", "contact": "tel",
}
BOOK_ALIASES = {
    "bookname": "book_name", "title": "book_name",
    "bookid": "book_id", "id": "book_id",
    "auth": "auth", "author": "auth",
    "category": "category",
    "publisher": "publisher",
    "publishtime": "publish_time", "publishdate": "publish_time",
    "numstorage": "num_storage", "stock": "num_storage", "stockquantity": "num_storage",
}
USER_EXPORT_FIELDS = ["StudentId", "Name", "IsAdmin", "tel", "CreateTime"]


def _normalize_record(record, aliases):
    result = {}
    for key, value in record.items():
        if key is None:
            continue
        norm = str(key).strip().replace("_", "").replace(" ", "").lower()
        if norm in aliases:
            result[aliases[norm]] = value
    return result


def _clean(value):
    return "" if value is None else str(value).strip()


def _truthy(value):
    if value is True:
        return True
    return str(value).strip().lower() in ("1", "true", "yes", "y", "admin")


class DataIOService:
    # ------------------------------------------------------------------ export
    @staticmethod
    def _default_path(kind, extension):
        os.makedirs(FILE_PATHS["export_dir"], exist_ok=True)
        stamp = datetime.now().strftime("%Y%m%d_%H%M%S")
        return os.path.join(FILE_PATHS["export_dir"], f"{kind}_export_{stamp}.{extension}")

    def export_users_csv(self, path=None):
        """Export user data (without password hashes) as CSV. Returns (bool, str)."""
        path = path or self._default_path("users", "csv")
        try:
            rows = db_manager.execute_query(
                "SELECT StudentId, Name, IsAdmin, tel, CreateTime FROM user ORDER BY StudentId"
            )
            os.makedirs(os.path.dirname(os.path.abspath(path)), exist_ok=True)
            with open(path, "w", newline="", encoding="utf-8-sig") as fh:
                writer = csv.DictWriter(fh, fieldnames=USER_EXPORT_FIELDS)
                writer.writeheader()
                writer.writerows(rows)
            log_operation("EXPORT_USERS", "system", f"Exported {len(rows)} users to {path}")
            return True, f"Exported {len(rows)} user(s) to {path}"
        except PermissionError:
            log_error("EXPORT_USERS", f"Permission denied: {path}")
            return False, "Permission denied while writing the export file."
        except OSError as exc:
            log_error("EXPORT_USERS", str(exc))
            return False, f"Could not write the export file: {exc}"

    def export_books_json(self, path=None):
        """Export book data as JSON. Returns (bool, str)."""
        path = path or self._default_path("books", "json")
        try:
            rows = db_manager.execute_query("SELECT * FROM book ORDER BY BookId")
            os.makedirs(os.path.dirname(os.path.abspath(path)), exist_ok=True)
            with open(path, "w", encoding="utf-8") as fh:
                json.dump(rows, fh, ensure_ascii=False, indent=2, default=str)
            log_operation("EXPORT_BOOKS", "system", f"Exported {len(rows)} books to {path}")
            return True, f"Exported {len(rows)} book(s) to {path}"
        except PermissionError:
            log_error("EXPORT_BOOKS", f"Permission denied: {path}")
            return False, "Permission denied while writing the export file."
        except OSError as exc:
            log_error("EXPORT_BOOKS", str(exc))
            return False, f"Could not write the export file: {exc}"

    # ------------------------------------------------------------------ import
    @staticmethod
    def _load_records(path):
        """Read a JSON or CSV file into a list of records. Returns (records|None, error)."""
        try:
            if not path or not os.path.isfile(path):
                return None, "File not found."
            extension = os.path.splitext(path)[1].lower()
            if extension == ".json":
                with open(path, "r", encoding="utf-8") as fh:
                    data = json.load(fh)
                if isinstance(data, dict):
                    lists = [value for value in data.values() if isinstance(value, list)]
                    if not lists:
                        return None, "JSON file must contain a list of records."
                    data = lists[0]
            elif extension == ".csv":
                with open(path, "r", encoding="utf-8-sig", newline="") as fh:
                    data = list(csv.DictReader(fh))
            else:
                return None, "Unsupported file format. Use .json or .csv."
            if not isinstance(data, list):
                return None, "The file does not contain a list of records."
            return data, ""
        except FileNotFoundError:
            return None, "File not found."
        except PermissionError:
            return None, "Permission denied while reading the file."
        except (json.JSONDecodeError, UnicodeDecodeError, csv.Error) as exc:
            return None, f"The file is malformed: {exc}"
        except OSError as exc:
            return None, f"File error: {exc}"

    @staticmethod
    def _summary(kind, added, skipped):
        text = f"Imported {added} {kind}(s); skipped {len(skipped)}."
        if skipped:
            text += " Reasons: " + " | ".join(skipped[:5])
        return text

    def import_users(self, path):
        """Import users from JSON/CSV. Returns (bool, str)."""
        records, error = self._load_records(path)
        if error:
            return False, error
        added, skipped = 0, []
        for index, raw in enumerate(records, start=1):
            if not isinstance(raw, dict):
                skipped.append(f"row {index}: not a record")
                continue
            rec = _normalize_record(raw, USER_ALIASES)
            sid = _clean(rec.get("student_id"))
            ok, message = user_service.register_user(
                sid, _clean(rec.get("name")), _clean(rec.get("password")), _clean(rec.get("tel")) or None
            )
            if not ok:
                skipped.append(f"row {index} ({sid or '?'}): {message}")
                continue
            if _truthy(rec.get("is_admin")):
                user_service.set_admin_permission(sid, True)
            added += 1
        log_operation("IMPORT_USERS", "system", f"Imported {added} users from {path}")
        return True, self._summary("user", added, skipped)

    def import_books(self, path):
        """Import books from JSON/CSV. Returns (bool, str)."""
        records, error = self._load_records(path)
        if error:
            return False, error
        added, skipped = 0, []
        for index, raw in enumerate(records, start=1):
            if not isinstance(raw, dict):
                skipped.append(f"row {index}: not a record")
                continue
            rec = _normalize_record(raw, BOOK_ALIASES)
            bid = _clean(rec.get("book_id"))
            stock = _clean(rec.get("num_storage")) or "0"
            ok, message = book_service.add_book(
                _clean(rec.get("book_name")),
                bid,
                _clean(rec.get("auth")),
                _clean(rec.get("category")) or None,
                _clean(rec.get("publisher")) or None,
                _clean(rec.get("publish_time")) or None,
                stock,
            )
            if not ok:
                skipped.append(f"row {index} ({bid or '?'}): {message}")
                continue
            added += 1
        log_operation("IMPORT_BOOKS", "system", f"Imported {added} books from {path}")
        return True, self._summary("book", added, skipped)


data_io_service = DataIOService()
