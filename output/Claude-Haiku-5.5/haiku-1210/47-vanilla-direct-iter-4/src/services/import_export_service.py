"""Import and export of user and book data in JSON and CSV formats."""
import csv
import datetime
import json
import os

from config.settings import FILE_PATHS
from services.auth_service import auth_service
from services.book_service import book_service
from services.user_service import user_service
from utils.logger import log_error, log_operation
from utils.validators import clean_text

USER_EXPORT_FIELDS = ["StudentId", "Name", "IsAdmin", "tel", "CreateTime", "UpdateTime"]
BOOK_EXPORT_FIELDS = [
    "BookName", "BookId", "Auth", "Category", "Publisher",
    "PublishTime", "NumStorage", "NumCanBorrow", "NumBookinged",
]


def _describe_error(exc):
    if isinstance(exc, FileNotFoundError):
        return "the file or directory was not found"
    if isinstance(exc, PermissionError):
        return "permission denied"
    return "an unexpected file error occurred"


class ImportExportService:
    """Exports users (CSV) and books (JSON); imports users and books from JSON or CSV."""

    # ----- helpers -------------------------------------------------------
    @staticmethod
    def _default_path(name, extension):
        stamp = datetime.datetime.now().strftime("%Y%m%d_%H%M%S")
        return os.path.join(FILE_PATHS["export_dir"], f"{name}_{stamp}.{extension}")

    @staticmethod
    def _write_file(path, encoding, writer, label):
        try:
            directory = os.path.dirname(os.path.abspath(path))
            os.makedirs(directory, exist_ok=True)
            with open(path, "w", encoding=encoding, newline="") as handle:
                count = writer(handle)
            log_operation("DATA_EXPORT", auth_service.current_operator(), f"Exported {count} {label} to {path}")
            return True, f"Exported {count} {label} to {path}."
        except (OSError, TypeError, ValueError) as exc:
            log_error("EXPORT", str(exc))
            return False, f"Export failed: {_describe_error(exc)}."

    @staticmethod
    def _read_records(file_path):
        """Read records from a JSON or CSV file. Returns (records, error_message)."""
        path = clean_text(file_path)
        if not path:
            return None, "No file path was given."
        extension = os.path.splitext(path)[1].lower()
        try:
            if extension == ".json":
                with open(path, "r", encoding="utf-8-sig") as handle:
                    data = json.load(handle)
                if isinstance(data, dict):
                    data = next((value for value in data.values() if isinstance(value, list)), [])
                if not isinstance(data, list):
                    return None, "The JSON file must contain a list of records."
                records = [item for item in data if isinstance(item, dict)]
            elif extension == ".csv":
                with open(path, "r", encoding="utf-8-sig", newline="") as handle:
                    reader = csv.DictReader(handle)
                    records = [
                        {(key or "").strip(): value for key, value in row.items()}
                        for row in reader
                    ]
            else:
                return None, "Unsupported file type. Use a .json or .csv file."
        except FileNotFoundError:
            return None, "File not found."
        except PermissionError:
            return None, "Permission denied while reading the file."
        except json.JSONDecodeError:
            return None, "The JSON file is malformed."
        except (OSError, ValueError, csv.Error) as exc:
            log_error("IMPORT_READ", str(exc))
            return None, "The file could not be read."
        return records, None

    # ----- exports -------------------------------------------------------
    def export_users_csv(self, file_path=None):
        """Export user accounts to CSV (passwords are never exported). Returns (success, message)."""
        path = clean_text(file_path) or self._default_path("users", "csv")
        users = user_service.get_all_users()

        def writer(handle):
            csv_writer = csv.DictWriter(handle, fieldnames=USER_EXPORT_FIELDS)
            csv_writer.writeheader()
            for user in users:
                csv_writer.writerow({field: user.get(field) for field in USER_EXPORT_FIELDS})
            return len(users)

        return self._write_file(path, "utf-8-sig", writer, "users")

    def export_books_json(self, file_path=None):
        """Export book records to JSON. Returns (success, message)."""
        path = clean_text(file_path) or self._default_path("books", "json")
        books = book_service.get_all_books()
        payload = [{field: row.get(field) for field in BOOK_EXPORT_FIELDS} for row in books]

        def writer(handle):
            json.dump(payload, handle, ensure_ascii=False, indent=2)
            return len(payload)

        return self._write_file(path, "utf-8", writer, "books")

    # ----- imports -------------------------------------------------------
    def import_books(self, file_path):
        """Import books from a JSON or CSV file. Returns (success, summary)."""
        records, error = self._read_records(file_path)
        if error:
            return False, error
        added, failed, errors = 0, 0, []
        for index, record in enumerate(records, start=1):
            ok, msg = book_service.add_book(
                record.get("BookName"),
                record.get("BookId"),
                record.get("Auth"),
                record.get("Category") or None,
                record.get("Publisher") or None,
                record.get("PublishTime") or None,
                record.get("NumStorage") or 0,
            )
            if ok:
                added += 1
            else:
                failed += 1
                if len(errors) < 10:
                    errors.append(f"Record {index}: {msg}")
        log_operation("BOOK_IMPORT", auth_service.current_operator(), f"Imported {added} books, {failed} failed")
        summary = f"Import finished: {added} added, {failed} failed."
        if errors:
            summary += "\n" + "\n".join(errors)
        return True, summary

    def import_users(self, file_path):
        """Import users from a JSON or CSV file. Each record needs a plain Password. Returns (success, summary)."""
        records, error = self._read_records(file_path)
        if error:
            return False, error
        added, failed, errors = 0, 0, []
        for index, record in enumerate(records, start=1):
            sid = clean_text(record.get("StudentId"))
            password = "" if record.get("Password") is None else str(record.get("Password"))
            ok, msg = user_service.register_user(
                sid,
                record.get("Name"),
                password,
                record.get("tel") or record.get("Tel") or None,
            )
            if ok:
                added += 1
                flag = clean_text(record.get("IsAdmin")).lower()
                if flag in ("1", "true", "yes", "y"):
                    user_service.set_admin_flag(sid, True)
            else:
                failed += 1
                if len(errors) < 10:
                    errors.append(f"Record {index}: {msg}")
        log_operation("USER_IMPORT", auth_service.current_operator(), f"Imported {added} users, {failed} failed")
        summary = f"Import finished: {added} added, {failed} failed."
        if errors:
            summary += "\n" + "\n".join(errors)
        return True, summary


import_export_service = ImportExportService()
