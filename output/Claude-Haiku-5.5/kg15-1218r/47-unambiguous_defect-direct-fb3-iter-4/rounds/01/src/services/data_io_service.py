"""Import and export of user and book data in JSON and CSV formats."""

import csv
import json
import os
from datetime import datetime

from config.settings import FILE_PATHS
from services.auth_service import auth_service
from services.book_service import book_service
from services.user_service import user_service
from utils.logger import log_error, log_operation

USER_EXPORT_FIELDS = ["StudentId", "Name", "IsAdmin", "tel", "CreateTime", "UpdateTime"]
BOOK_EXPORT_FIELDS = ["BookName", "BookId", "Auth", "Category", "Publisher", "PublishTime",
                      "NumStorage", "NumCanBorrow", "NumBookinged"]

BOOK_FIELD_ALIASES = {
    "bookname": "BookName", "title": "BookName",
    "bookid": "BookId", "id": "BookId", "isbn": "BookId",
    "auth": "Auth", "author": "Auth",
    "category": "Category",
    "publisher": "Publisher",
    "publishtime": "PublishTime", "publishdate": "PublishTime", "publicationdate": "PublishTime",
    "numstorage": "NumStorage", "stock": "NumStorage", "quantity": "NumStorage",
}

USER_FIELD_ALIASES = {
    "studentid": "StudentId", "studentno": "StudentId", "id": "StudentId",
    "name": "Name",
    "password": "Password",
    "tel": "tel", "contact": "tel", "phone": "tel",
    "isadmin": "IsAdmin", "admin": "IsAdmin",
}


def _text(value):
    return "" if value is None else str(value).strip()


def _text_or_none(value):
    text = _text(value)
    return text or None


class DataIOService:
    """Exports users (CSV) and books (JSON); imports books and users from JSON or CSV."""

    @staticmethod
    def _timestamp():
        return datetime.now().strftime("%Y%m%d_%H%M%S")

    @staticmethod
    def _resolve_path(file_path, filename):
        if file_path:
            return file_path
        return os.path.join(FILE_PATHS["export_dir"], filename)

    def export_users_csv(self, file_path=None):
        """Export user accounts to CSV (password hashes are never exported). Returns path or None."""
        try:
            users = user_service.get_all_users()
            path = self._resolve_path(file_path, f"users_{self._timestamp()}.csv")
            os.makedirs(os.path.dirname(path) or ".", exist_ok=True)
            with open(path, "w", newline="", encoding="utf-8-sig") as handle:
                writer = csv.DictWriter(handle, fieldnames=USER_EXPORT_FIELDS, extrasaction="ignore")
                writer.writeheader()
                writer.writerows(users)
            log_operation("EXPORT_USERS", auth_service.actor_id(), f"{len(users)} users -> {path}")
            return path
        except (OSError, csv.Error) as exc:
            log_error("export users", str(exc))
            return None

    def export_books_json(self, file_path=None):
        """Export book records to JSON. Returns path or None."""
        try:
            books = book_service.get_all_books()
            path = self._resolve_path(file_path, f"books_{self._timestamp()}.json")
            os.makedirs(os.path.dirname(path) or ".", exist_ok=True)
            payload = [{field: book.get(field) for field in BOOK_EXPORT_FIELDS} for book in books]
            with open(path, "w", encoding="utf-8") as handle:
                json.dump(payload, handle, ensure_ascii=False, indent=2)
            log_operation("EXPORT_BOOKS", auth_service.actor_id(), f"{len(books)} books -> {path}")
            return path
        except (OSError, TypeError, ValueError) as exc:
            log_error("export books", str(exc))
            return None

    @staticmethod
    def _read_records(file_path):
        """Read records from a JSON or CSV file. Returns (list or None, error message)."""
        if not file_path:
            return None, "No file path was provided."
        try:
            ext = os.path.splitext(file_path)[1].lower()
            if ext == ".json":
                with open(file_path, encoding="utf-8-sig") as handle:
                    data = json.load(handle)
                if isinstance(data, dict):
                    lists = [value for value in data.values() if isinstance(value, list)]
                    data = lists[0] if lists else None
                if not isinstance(data, list):
                    return None, "JSON file must contain a list of records."
                records = data
            elif ext == ".csv":
                with open(file_path, newline="", encoding="utf-8-sig") as handle:
                    records = list(csv.DictReader(handle))
            else:
                return None, "Unsupported file type. Use a .json or .csv file."
            return [record for record in records if isinstance(record, dict)], ""
        except FileNotFoundError:
            log_error("import", f"file not found: {file_path}")
            return None, f"File not found: {file_path}"
        except PermissionError:
            log_error("import", f"permission denied: {file_path}")
            return None, f"Permission denied while reading: {file_path}"
        except (ValueError, csv.Error) as exc:
            log_error("import", str(exc))
            return None, "The file could not be parsed. Check its format."
        except OSError as exc:
            log_error("import", str(exc))
            return None, "The file could not be read."

    @staticmethod
    def _normalize(record, aliases):
        result = {}
        for key, value in record.items():
            if key is None:
                continue
            canonical = aliases.get(str(key).strip().lower().replace("_", "").replace(" ", ""))
            if canonical:
                result[canonical] = value
        return result

    def import_books(self, file_path):
        """Import books from JSON/CSV. Duplicates and invalid rows are skipped. Returns (bool, str)."""
        records, error = self._read_records(file_path)
        if records is None:
            return False, error
        added, failed = 0, []
        for index, raw in enumerate(records, start=1):
            rec = self._normalize(raw, BOOK_FIELD_ALIASES)
            ok, message = book_service.add_book(
                _text(rec.get("BookName")),
                _text(rec.get("BookId")),
                _text(rec.get("Auth")),
                _text_or_none(rec.get("Category")),
                _text_or_none(rec.get("Publisher")),
                _text_or_none(rec.get("PublishTime")),
                _text(rec.get("NumStorage")) or "0",
            )
            if ok:
                added += 1
            else:
                failed.append(f"record {index}: {message}")
        summary = f"Import finished: {added} book(s) added, {len(failed)} skipped."
        if failed:
            summary += "\n" + "\n".join(failed[:10])
            if len(failed) > 10:
                summary += f"\n... and {len(failed) - 10} more"
        log_operation("IMPORT_BOOKS", auth_service.actor_id(), f"file={file_path} added={added}")
        return True, summary

    def import_users(self, file_path):
        """Import users from JSON/CSV. Returns (bool, str)."""
        records, error = self._read_records(file_path)
        if records is None:
            return False, error
        added, failed = 0, []
        for index, raw in enumerate(records, start=1):
            rec = self._normalize(raw, USER_FIELD_ALIASES)
            sid = _text(rec.get("StudentId"))
            ok, message = user_service.register_user(
                sid, _text(rec.get("Name")), _text(rec.get("Password")), _text_or_none(rec.get("tel")))
            if ok:
                added += 1
                if _text(rec.get("IsAdmin")).lower() in ("1", "true", "yes", "y", "admin"):
                    user_service.set_admin(sid, True)
            else:
                failed.append(f"record {index}: {message}")
        summary = f"Import finished: {added} user(s) added, {len(failed)} skipped."
        if failed:
            summary += "\n" + "\n".join(failed[:10])
            if len(failed) > 10:
                summary += f"\n... and {len(failed) - 10} more"
        log_operation("IMPORT_USERS", auth_service.actor_id(), f"file={file_path} added={added}")
        return True, summary


data_io_service = DataIOService()
