"""Batch import and export of user and book data (CSV and JSON)."""
import csv
import json
import os
from datetime import datetime

from config import settings
from services.auth_service import auth_service
from services.book_service import book_service
from services.user_service import user_service
from utils.errors import DatabaseError
from utils.logger import log_error, log_operation

USER_EXPORT_FIELDS = ["StudentId", "Name", "IsAdmin", "tel"]
BOOK_EXPORT_FIELDS = ["BookName", "BookId", "Auth", "Category", "Publisher", "PublishTime", "NumStorage"]
MAX_REPORTED_ERRORS = 10


def _actor():
    user = auth_service.current_user
    return user["StudentId"] if user else "system"


def _export_path(prefix, extension):
    directory = settings.FILE_PATHS["export_dir"]
    os.makedirs(directory, exist_ok=True)
    stamp = datetime.now().strftime("%Y%m%d_%H%M%S")
    return os.path.join(directory, f"{prefix}_{stamp}.{extension}")


def _text(value):
    return "" if value is None else str(value).strip()


def _text_or_none(value):
    text = _text(value)
    return text if text else None


def _truthy(value):
    return _text(value).lower() in ("1", "true", "yes", "y")


class DataService:
    # ----- export ----------------------------------------------------------
    def export_users_csv(self, file_path=None):
        """Export user data (without password hashes) to CSV. Returns the path or None."""
        try:
            path = file_path or _export_path("users_export", "csv")
            users = user_service.get_all_users()
            with open(path, "w", newline="", encoding="utf-8-sig") as handle:
                writer = csv.DictWriter(handle, fieldnames=USER_EXPORT_FIELDS, extrasaction="ignore")
                writer.writeheader()
                writer.writerows(users)
            log_operation("EXPORT_USERS", _actor(), f"exported {len(users)} user(s) to {path}")
            return path
        except (OSError, csv.Error, DatabaseError) as exc:
            log_error("EXPORT_USERS", str(exc))
            return None

    def export_books_json(self, file_path=None):
        """Export book data to JSON. Returns the path or None."""
        try:
            path = file_path or _export_path("books_export", "json")
            books = book_service.get_all_books()
            payload = [{key: book.get(key) for key in BOOK_EXPORT_FIELDS} for book in books]
            with open(path, "w", encoding="utf-8") as handle:
                json.dump(payload, handle, ensure_ascii=False, indent=2)
            log_operation("EXPORT_BOOKS", _actor(), f"exported {len(payload)} book(s) to {path}")
            return path
        except (OSError, TypeError, ValueError, DatabaseError) as exc:
            log_error("EXPORT_BOOKS", str(exc))
            return None

    # ----- import ----------------------------------------------------------
    def import_file(self, file_path, data_type):
        """Import users or books from a .json or .csv file. Returns (success, message)."""
        path = _text(file_path).strip('"').strip("'")
        if not path:
            return False, "No file path was provided."
        if data_type not in ("users", "books"):
            return False, "Unknown data type."
        records = self._read_records(path)
        if records is None:
            return False, (f"Could not read '{path}'. Check the path, the format (.json or .csv) "
                           "and the file permissions.")
        if not records:
            return False, "The file contains no records."
        if data_type == "users":
            return self._import_users(records)
        return self._import_books(records)

    @staticmethod
    def _read_records(path):
        """Return a list of record dicts, or None if the file cannot be read."""
        extension = os.path.splitext(path)[1].lower()
        try:
            if extension == ".json":
                with open(path, "r", encoding="utf-8") as handle:
                    data = json.load(handle)
                if isinstance(data, dict):
                    lists = [value for value in data.values() if isinstance(value, list)]
                    data = lists[0] if lists else []
                if not isinstance(data, list):
                    return None
                return [dict(item) for item in data if isinstance(item, dict)]
            if extension == ".csv":
                with open(path, "r", newline="", encoding="utf-8-sig") as handle:
                    return [dict(row) for row in csv.DictReader(handle)]
            log_error("IMPORT", f"unsupported file extension '{extension}'")
            return None
        except FileNotFoundError:
            log_error("IMPORT", f"file not found: {path}")
            return None
        except PermissionError:
            log_error("IMPORT", f"permission denied: {path}")
            return None
        except (OSError, ValueError, csv.Error) as exc:
            log_error("IMPORT", f"cannot parse {path}: {exc}")
            return None

    @staticmethod
    def _summary(kind, added, errors):
        message = f"Imported {added} {kind}(s); {len(errors)} record(s) skipped."
        if errors:
            shown = errors[:MAX_REPORTED_ERRORS]
            message += "\n  " + "\n  ".join(shown)
            if len(errors) > MAX_REPORTED_ERRORS:
                message += f"\n  ... and {len(errors) - MAX_REPORTED_ERRORS} more"
        return message

    def _import_users(self, records):
        added, errors = 0, []
        for index, record in enumerate(records, start=1):
            sid = _text(record.get("StudentId"))
            name = _text(record.get("Name"))
            password = record.get("Password")
            if password is None or str(password) == "":
                errors.append(f"record {index}: missing Password")
                continue
            contact = _text_or_none(record.get("tel") or record.get("Tel"))
            ok, message = user_service.register_user(sid, name, str(password), contact)
            if not ok:
                errors.append(f"record {index}: {message}")
                continue
            added += 1
            if _truthy(record.get("IsAdmin")):
                user_service.set_user_role(sid, True)
        log_operation("IMPORT_USERS", _actor(), f"imported {added} user(s)")
        return True, self._summary("user", added, errors)

    def _import_books(self, records):
        added, errors = 0, []
        for index, record in enumerate(records, start=1):
            raw_stock = record.get("NumStorage")
            stock = "0" if raw_stock in (None, "") else str(raw_stock).strip()
            ok, message = book_service.add_book(
                _text(record.get("BookName")),
                _text(record.get("BookId")),
                _text(record.get("Auth")),
                _text_or_none(record.get("Category")),
                _text_or_none(record.get("Publisher")),
                _text_or_none(record.get("PublishTime")),
                stock,
            )
            if not ok:
                errors.append(f"record {index}: {message}")
                continue
            added += 1
        log_operation("IMPORT_BOOKS", _actor(), f"imported {added} book(s)")
        return True, self._summary("book", added, errors)


data_service = DataService()
