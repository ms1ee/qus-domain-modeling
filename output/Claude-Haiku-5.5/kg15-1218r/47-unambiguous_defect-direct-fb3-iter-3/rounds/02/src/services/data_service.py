"""Batch import and export of user and book data in JSON and CSV formats."""
import csv
import json
import os
from datetime import datetime

from config.settings import FILE_PATHS
from services.book_service import book_service
from services.user_service import user_service
from utils.logger import log_error, log_operation

BOOK_EXPORT_FIELDS = ["BookName", "BookId", "Auth", "Category", "Publisher", "PublishTime",
                      "NumStorage", "NumCanBorrow", "NumBookinged"]
USER_EXPORT_FIELDS = ["StudentId", "Name", "IsAdmin", "tel", "CreateTime", "UpdateTime"]
FILE_ERRORS = (OSError, ValueError, csv.Error)


def _pick(record, *names):
    """Return the first non-empty value among the given (lower-case) keys."""
    for name in names:
        value = record.get(name)
        if value not in (None, ""):
            return str(value).strip()
    return ""


class DataService:
    """Exports user (CSV) and book (JSON or CSV) data and imports JSON/CSV records."""

    @staticmethod
    def _default_path(prefix, extension):
        stamp = datetime.now().strftime("%Y%m%d_%H%M%S")
        return os.path.join(FILE_PATHS["export_dir"], f"{prefix}_{stamp}.{extension}")

    @staticmethod
    def _ensure_parent(path):
        directory = os.path.dirname(os.path.abspath(path))
        os.makedirs(directory, exist_ok=True)

    def export_users_csv(self, path=None):
        """Export users (without password hashes) to CSV. Returns the file path or None."""
        try:
            users = user_service.get_all_users()
            target = path or self._default_path("users", "csv")
            self._ensure_parent(target)
            with open(target, "w", newline="", encoding="utf-8") as handle:
                writer = csv.DictWriter(handle, fieldnames=USER_EXPORT_FIELDS, extrasaction="ignore")
                writer.writeheader()
                writer.writerows(users)
            log_operation("EXPORT", "system", f"Exported {len(users)} users to {target}")
            return target
        except FILE_ERRORS as exc:
            log_error("export_users_csv", str(exc))
            return None

    def export_books_json(self, path=None):
        """Export books to JSON. Returns the file path or None."""
        try:
            books = book_service.get_all_books()
            target = path or self._default_path("books", "json")
            self._ensure_parent(target)
            records = [{key: row.get(key) for key in BOOK_EXPORT_FIELDS} for row in books]
            with open(target, "w", encoding="utf-8") as handle:
                json.dump(records, handle, ensure_ascii=False, indent=2)
            log_operation("EXPORT", "system", f"Exported {len(records)} books to {target}")
            return target
        except FILE_ERRORS as exc:
            log_error("export_books_json", str(exc))
            return None

    def export_books_csv(self, path=None):
        """Export books to CSV. Returns the file path or None."""
        try:
            books = book_service.get_all_books()
            target = path or self._default_path("books", "csv")
            self._ensure_parent(target)
            with open(target, "w", newline="", encoding="utf-8") as handle:
                writer = csv.DictWriter(handle, fieldnames=BOOK_EXPORT_FIELDS, extrasaction="ignore")
                writer.writeheader()
                writer.writerows(books)
            log_operation("EXPORT", "system", f"Exported {len(books)} books to {target}")
            return target
        except FILE_ERRORS as exc:
            log_error("export_books_csv", str(exc))
            return None

    @staticmethod
    def _load_records(path):
        extension = os.path.splitext(path)[1].lower()
        if extension == ".json":
            with open(path, "r", encoding="utf-8") as handle:
                data = json.load(handle)
            if isinstance(data, dict):
                for key in ("books", "users", "records", "data"):
                    if isinstance(data.get(key), list):
                        data = data[key]
                        break
            if not isinstance(data, list):
                raise ValueError("JSON file must contain a list of records.")
            return [{str(k).strip().lower(): v for k, v in item.items()} for item in data if isinstance(item, dict)]
        if extension == ".csv":
            with open(path, "r", newline="", encoding="utf-8-sig") as handle:
                reader = csv.DictReader(handle)
                return [{str(k).strip().lower(): v for k, v in row.items() if k} for row in reader]
        raise ValueError("Unsupported file type. Use a .json or .csv file.")

    def import_books(self, path):
        """Import books from JSON or CSV. Duplicate or invalid records are skipped."""
        try:
            records = self._load_records(path)
        except FILE_ERRORS as exc:
            log_error("import_books", str(exc))
            return False, f"Could not read the file. Check the path and format. ({exc})"
        added, skipped, errors = 0, 0, []
        for index, record in enumerate(records, start=1):
            ok, message = book_service.add_book(
                _pick(record, "bookname", "book_name", "title"),
                _pick(record, "bookid", "book_id", "isbn", "id"),
                _pick(record, "auth", "author"),
                _pick(record, "category") or None,
                _pick(record, "publisher") or None,
                _pick(record, "publishtime", "publish_time") or None,
                _pick(record, "numstorage", "num_storage", "stock") or "0",
            )
            if ok:
                added += 1
            else:
                skipped += 1
                if len(errors) < 5:
                    errors.append(f"record {index}: {message}")
        summary = f"Imported {added} book(s), skipped {skipped}."
        if errors:
            summary += " Examples: " + " | ".join(errors)
        log_operation("IMPORT", "system", summary)
        return True, summary

    def import_users(self, path):
        """Import users from JSON or CSV. Passwords are hashed on import."""
        try:
            records = self._load_records(path)
        except FILE_ERRORS as exc:
            log_error("import_users", str(exc))
            return False, f"Could not read the file. Check the path and format. ({exc})"
        added, skipped, errors = 0, 0, []
        for index, record in enumerate(records, start=1):
            student_id = _pick(record, "studentid", "student_id")
            ok, message = user_service.register_user(
                student_id,
                _pick(record, "name"),
                _pick(record, "password"),
                _pick(record, "tel", "contact") or None,
            )
            if ok and _pick(record, "isadmin", "is_admin", "admin").lower() in ("1", "true", "yes", "y"):
                user_service.set_user_role(student_id, True)
            if ok:
                added += 1
            else:
                skipped += 1
                if len(errors) < 5:
                    errors.append(f"record {index}: {message}")
        summary = f"Imported {added} user(s), skipped {skipped}."
        if errors:
            summary += " Examples: " + " | ".join(errors)
        log_operation("IMPORT", "system", summary)
        return True, summary


data_service = DataService()
