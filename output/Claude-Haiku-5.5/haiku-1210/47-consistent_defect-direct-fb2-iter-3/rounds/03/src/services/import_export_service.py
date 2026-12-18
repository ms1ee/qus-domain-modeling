"""Import and export of user and book data in CSV and JSON formats."""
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
MAX_REPORTED_ERRORS = 5


def _operator():
    return auth_service.current_student_id() or "system"


def _text(value):
    return "" if value is None else str(value).strip()


def _field(record, key):
    return _text(record.get(key)) or None


def _truthy(value):
    return _text(value).lower() in ("1", "true", "yes", "y")


def _default_path(name, extension):
    os.makedirs(FILE_PATHS["export_dir"], exist_ok=True)
    stamp = datetime.now().strftime("%Y%m%d_%H%M%S")
    return os.path.join(FILE_PATHS["export_dir"], f"{name}_{stamp}.{extension}")


class ImportExportService:
    """Exports users (CSV) and books (JSON); imports users and books from JSON or CSV."""

    def export_users_csv(self, path=None):
        """Export user data (without passwords) to CSV. Returns the file path or None."""
        try:
            target = path or _default_path("users", "csv")
            users = user_service.get_all_users()
            with open(target, "w", newline="", encoding="utf-8-sig") as handle:
                writer = csv.DictWriter(handle, fieldnames=USER_EXPORT_FIELDS, extrasaction="ignore")
                writer.writeheader()
                for user in users:
                    writer.writerow(user)
        except (OSError, csv.Error, ValueError) as exc:
            log_error("export_users_csv", str(exc))
            return None
        log_operation("export_users", _operator(), f"exported {len(users)} users to {target}")
        return target

    def export_books_json(self, path=None):
        """Export book data to JSON. Returns the file path or None."""
        try:
            target = path or _default_path("books", "json")
            books = book_service.get_all_books()
            with open(target, "w", encoding="utf-8") as handle:
                json.dump(books, handle, ensure_ascii=False, indent=2, default=str)
        except (OSError, TypeError, ValueError) as exc:
            log_error("export_books_json", str(exc))
            return None
        log_operation("export_books", _operator(), f"exported {len(books)} books to {target}")
        return target

    @staticmethod
    def _load_records(path):
        extension = os.path.splitext(path)[1].lower()
        if extension == ".json":
            with open(path, encoding="utf-8") as handle:
                data = json.load(handle)
            if isinstance(data, dict):
                for key in ("users", "books", "records", "data"):
                    if isinstance(data.get(key), list):
                        data = data[key]
                        break
                else:
                    raise ValueError("the JSON file does not contain a list of records")
            if not isinstance(data, list):
                raise ValueError("the JSON file does not contain a list of records")
            return [item if isinstance(item, dict) else {} for item in data]
        if extension == ".csv":
            with open(path, newline="", encoding="utf-8-sig") as handle:
                return list(csv.DictReader(handle))
        raise ValueError("unsupported file format; use .json or .csv")

    @staticmethod
    def _summary(kind, imported, total, errors):
        text = f"Imported {imported} of {total} {kind}."
        if errors:
            text += f" {len(errors)} record(s) failed. First problems: " + "; ".join(errors[:MAX_REPORTED_ERRORS])
        return text

    def import_users(self, path):
        """Import users from a JSON or CSV file. Returns (success, message)."""
        try:
            records = self._load_records(path)
        except (OSError, ValueError, UnicodeDecodeError, csv.Error) as exc:
            log_error("import_users", str(exc))
            return False, f"Could not read the file: {exc}"
        imported, errors = 0, []
        for index, record in enumerate(records, start=1):
            sid = _text(record.get("StudentId"))
            ok, message = user_service.register_user(sid, _text(record.get("Name")),
                                                     _text(record.get("Password")), _field(record, "tel"))
            if ok:
                imported += 1
                if _truthy(record.get("IsAdmin")):
                    user_service.set_user_role(sid, True)
            else:
                errors.append(f"record {index}: {message}")
        log_operation("import_users", _operator(), f"imported {imported} of {len(records)} users from {path}")
        return imported > 0, self._summary("user(s)", imported, len(records), errors)

    def import_books(self, path):
        """Import books from a JSON or CSV file. Returns (success, message)."""
        try:
            records = self._load_records(path)
        except (OSError, ValueError, UnicodeDecodeError, csv.Error) as exc:
            log_error("import_books", str(exc))
            return False, f"Could not read the file: {exc}"
        imported, errors = 0, []
        for index, record in enumerate(records, start=1):
            ok, message = book_service.add_book(
                _text(record.get("BookName")),
                _text(record.get("BookId")),
                _text(record.get("Auth")),
                _field(record, "Category"),
                _field(record, "Publisher"),
                _field(record, "PublishTime"),
                _text(record.get("NumStorage")) or "0",
            )
            if ok:
                imported += 1
            else:
                errors.append(f"record {index}: {message}")
        log_operation("import_books", _operator(), f"imported {imported} of {len(records)} books from {path}")
        return imported > 0, self._summary("book(s)", imported, len(records), errors)


import_export_service = ImportExportService()
