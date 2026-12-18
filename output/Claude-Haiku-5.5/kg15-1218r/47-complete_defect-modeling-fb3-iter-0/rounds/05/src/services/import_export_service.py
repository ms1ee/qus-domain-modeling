"""Batch import and export of user and book data in JSON and CSV formats."""
import csv
import json
import os
from datetime import datetime

from config.settings import FILE_PATHS
from services.auth_service import auth_service
from services.book_service import book_service
from services.user_service import user_service
from utils.logger import log_error, log_operation
from utils.validators import normalize

FILE_ERRORS = (OSError, ValueError, csv.Error)

USER_EXPORT_COLUMNS = ["StudentId", "Name", "IsAdmin", "tel", "CreateTime", "UpdateTime"]
BOOK_EXPORT_COLUMNS = ["BookName", "BookId", "Auth", "Category", "Publisher",
                       "PublishTime", "NumStorage", "NumCanBorrow", "NumBookinged"]


def _norm_key(key):
    return str(key).lower().replace("_", "").replace(" ", "")


def _pick(record, *names):
    """Return the first non-empty value among the (normalized) field names."""
    lookup = {_norm_key(k): v for k, v in record.items() if k is not None}
    for name in names:
        value = lookup.get(name)
        if value is not None and str(value).strip() != "":
            return str(value).strip()
    return ""


def _truthy(value):
    return str(value).strip().lower() in ("1", "true", "yes", "y", "admin")


def _describe_error(exc):
    if isinstance(exc, FileNotFoundError):
        return "file not found."
    if isinstance(exc, PermissionError):
        return "permission denied while accessing the file."
    return f"invalid file content ({exc})."


def _read_records(file_path):
    ext = os.path.splitext(file_path)[1].lower()
    if ext == ".json":
        with open(file_path, "r", encoding="utf-8") as handle:
            data = json.load(handle)
        if isinstance(data, dict):
            for key in ("books", "users", "records", "data"):
                if isinstance(data.get(key), list):
                    data = data[key]
                    break
        if not isinstance(data, list):
            raise ValueError("JSON must contain a list of records")
        return [record for record in data if isinstance(record, dict)]
    if ext == ".csv":
        with open(file_path, "r", encoding="utf-8-sig", newline="") as handle:
            return list(csv.DictReader(handle))
    raise ValueError("unsupported file type; use a .json or .csv file")


class ImportExportService:
    """Exports user/book data and imports records from JSON or CSV files."""

    @staticmethod
    def _default_path(name, extension):
        export_dir = FILE_PATHS["export_dir"]
        os.makedirs(export_dir, exist_ok=True)
        stamp = datetime.now().strftime("%Y%m%d_%H%M%S")
        return os.path.join(export_dir, f"{name}_{stamp}.{extension}")

    # ----- export -----
    def export_users_csv(self, file_path=None):
        """Export user data (without password hashes) as CSV. Returns the path or None."""
        try:
            path = file_path or self._default_path("users", "csv")
            users = user_service.get_all_users()
            os.makedirs(os.path.dirname(os.path.abspath(path)), exist_ok=True)
            with open(path, "w", encoding="utf-8", newline="") as handle:
                writer = csv.DictWriter(handle, fieldnames=USER_EXPORT_COLUMNS, extrasaction="ignore")
                writer.writeheader()
                for user in users:
                    writer.writerow(user.to_dict())
            log_operation("EXPORT_USERS", auth_service.actor_id(), f"{len(users)} users -> {path}")
            return path
        except FILE_ERRORS as exc:
            log_error("export_users_csv", str(exc))
            return None

    def export_books_json(self, file_path=None):
        """Export book data as JSON. Returns the path or None."""
        try:
            path = file_path or self._default_path("books", "json")
            books = [book.to_dict() for book in book_service.get_all_books()]
            os.makedirs(os.path.dirname(os.path.abspath(path)), exist_ok=True)
            with open(path, "w", encoding="utf-8") as handle:
                json.dump(books, handle, ensure_ascii=False, indent=2)
            log_operation("EXPORT_BOOKS", auth_service.actor_id(), f"{len(books)} books -> {path}")
            return path
        except FILE_ERRORS as exc:
            log_error("export_books_json", str(exc))
            return None

    def export_books_csv(self, file_path=None):
        """Export book data as CSV. Returns the path or None."""
        try:
            path = file_path or self._default_path("books", "csv")
            books = [book.to_dict() for book in book_service.get_all_books()]
            os.makedirs(os.path.dirname(os.path.abspath(path)), exist_ok=True)
            with open(path, "w", encoding="utf-8", newline="") as handle:
                writer = csv.DictWriter(handle, fieldnames=BOOK_EXPORT_COLUMNS, extrasaction="ignore")
                writer.writeheader()
                for book in books:
                    writer.writerow(book)
            log_operation("EXPORT_BOOKS", auth_service.actor_id(), f"{len(books)} books -> {path}")
            return path
        except FILE_ERRORS as exc:
            log_error("export_books_csv", str(exc))
            return None

    # ----- import -----
    def import_books(self, file_path):
        """Import books from a JSON or CSV file. Returns (bool any_added, str summary)."""
        try:
            records = _read_records(normalize(file_path))
        except FILE_ERRORS as exc:
            log_error("import_books", str(exc))
            return False, f"Import failed: {_describe_error(exc)}"
        if not records:
            return False, "Import failed: no records found in the file."

        added, errors = 0, []
        for index, record in enumerate(records, start=1):
            ok, msg = book_service.add_book(
                _pick(record, "bookname", "title", "name"),
                _pick(record, "bookid", "isbn", "id"),
                _pick(record, "auth", "author"),
                _pick(record, "category") or None,
                _pick(record, "publisher") or None,
                _pick(record, "publishtime", "publicationtime", "date") or None,
                _pick(record, "numstorage", "stock", "quantity", "copies") or "0",
            )
            if ok:
                added += 1
            else:
                errors.append(f"record {index}: {msg}")

        summary = f"Imported {added} of {len(records)} book record(s)."
        if errors:
            summary += " Skipped: " + "; ".join(errors[:5]) + (" ..." if len(errors) > 5 else "")
        log_operation("IMPORT_BOOKS", auth_service.actor_id(), summary)
        return added > 0, summary

    def import_users(self, file_path):
        """Import users from a JSON or CSV file. Returns (bool any_added, str summary)."""
        try:
            records = _read_records(normalize(file_path))
        except FILE_ERRORS as exc:
            log_error("import_users", str(exc))
            return False, f"Import failed: {_describe_error(exc)}"
        if not records:
            return False, "Import failed: no records found in the file."

        added, errors = 0, []
        for index, record in enumerate(records, start=1):
            sid = _pick(record, "studentid", "id")
            password = _pick(record, "password") or "changeme"
            ok, msg = user_service.register_user(
                sid, _pick(record, "name"), password, _pick(record, "tel", "contact", "phone") or None)
            if not ok:
                errors.append(f"record {index}: {msg}")
                continue
            added += 1
            if _truthy(_pick(record, "isadmin", "admin")):
                user_service.set_permission(sid, True)

        summary = f"Imported {added} of {len(records)} user record(s)."
        if errors:
            summary += " Skipped: " + "; ".join(errors[:5]) + (" ..." if len(errors) > 5 else "")
        log_operation("IMPORT_USERS", auth_service.actor_id(), summary)
        return added > 0, summary


import_export_service = ImportExportService()
