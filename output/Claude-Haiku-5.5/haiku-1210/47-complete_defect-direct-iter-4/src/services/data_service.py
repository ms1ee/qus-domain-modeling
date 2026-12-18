"""Import and export of user and book data (JSON and CSV)."""
import csv
import json
import os
import re
from datetime import datetime

from config import settings
from services.book_service import book_service
from services.user_service import user_service
from utils.logger import log_error, log_operation

USER_EXPORT_FIELDS = ["StudentId", "Name", "IsAdmin", "tel", "CreateTime", "UpdateTime"]

BOOK_IMPORT_ALIASES = {
    "bookname": "BookName", "title": "BookName", "name": "BookName",
    "bookid": "BookId", "id": "BookId", "isbn": "BookId",
    "auth": "Auth", "author": "Auth", "writer": "Auth",
    "category": "Category", "type": "Category",
    "publisher": "Publisher",
    "publishtime": "PublishTime", "publicationtime": "PublishTime", "publishdate": "PublishTime",
    "numstorage": "NumStorage", "stock": "NumStorage", "stockquantity": "NumStorage",
    "quantity": "NumStorage",
}

USER_IMPORT_ALIASES = {
    "studentid": "StudentId", "studentno": "StudentId", "id": "StudentId",
    "name": "Name", "username": "Name",
    "password": "Password", "pwd": "Password",
    "tel": "tel", "contact": "tel", "phone": "tel", "email": "tel",
}


def _normalize_key(key):
    return re.sub(r"[^a-z0-9]", "", str(key).lower())


def _to_text(value):
    if value is None:
        return ""
    if isinstance(value, float) and value.is_integer():
        return str(int(value))
    return str(value).strip()


class DataService:

    @staticmethod
    def _export_path(default_name, output_path, extension):
        if output_path:
            path = output_path
        else:
            os.makedirs(settings.FILE_PATHS["export_dir"], exist_ok=True)
            stamp = datetime.now().strftime("%Y%m%d_%H%M%S")
            path = os.path.join(settings.FILE_PATHS["export_dir"], f"{default_name}_{stamp}")
        if not path.lower().endswith(extension):
            path += extension
        return path

    def export_users_csv(self, output_path=None):
        """Export user accounts (without password hashes) to CSV. Returns path or None."""
        try:
            users = user_service.get_all_users()
            path = self._export_path("users", output_path, ".csv")
            os.makedirs(os.path.dirname(os.path.abspath(path)), exist_ok=True)
            with open(path, "w", newline="", encoding="utf-8-sig") as handle:
                writer = csv.DictWriter(handle, fieldnames=USER_EXPORT_FIELDS, extrasaction="ignore")
                writer.writeheader()
                for user in users:
                    writer.writerow(user)
            log_operation("EXPORT_USERS", "admin", f"{len(users)} users -> {path}")
            return path
        except (OSError, csv.Error) as exc:
            log_error("export_users", str(exc))
            return None

    def export_books_json(self, output_path=None):
        """Export all book records to JSON. Returns path or None."""
        try:
            books = book_service.get_all_books()
            path = self._export_path("books", output_path, ".json")
            os.makedirs(os.path.dirname(os.path.abspath(path)), exist_ok=True)
            with open(path, "w", encoding="utf-8") as handle:
                json.dump(books, handle, ensure_ascii=False, indent=2, default=str)
            log_operation("EXPORT_BOOKS", "admin", f"{len(books)} books -> {path}")
            return path
        except (OSError, TypeError, ValueError) as exc:
            log_error("export_books", str(exc))
            return None

    def _load_records(self, file_path):
        """Read records from a JSON or CSV file. Returns (records or None, error message)."""
        path = "" if file_path is None else str(file_path).strip().strip('"').strip("'")
        if not path or not os.path.isfile(path):
            return None, f"File not found: {path or '(empty path)'}"
        extension = os.path.splitext(path)[1].lower()
        try:
            if extension == ".json":
                with open(path, encoding="utf-8-sig") as handle:
                    data = json.load(handle)
                if isinstance(data, dict):
                    for key in ("users", "books", "items", "data", "records"):
                        if isinstance(data.get(key), list):
                            data = data[key]
                            break
                if not isinstance(data, list):
                    return None, "JSON file must contain a list of records."
                return data, ""
            if extension == ".csv":
                with open(path, newline="", encoding="utf-8-sig") as handle:
                    return list(csv.DictReader(handle)), ""
            return None, "Unsupported file format. Please use .json or .csv."
        except PermissionError:
            log_error("import", f"permission denied: {path}")
            return None, "Permission denied while reading the file."
        except FileNotFoundError:
            return None, "File not found."
        except (json.JSONDecodeError, UnicodeDecodeError, csv.Error) as exc:
            log_error("import", f"parse error in {path}: {exc}")
            return None, f"Could not parse the file: {exc}"
        except OSError as exc:
            log_error("import", str(exc))
            return None, f"File error: {exc}"

    @staticmethod
    def _map_record(record, aliases):
        mapped = {}
        for key, value in record.items():
            canonical = aliases.get(_normalize_key(key))
            if canonical:
                mapped[canonical] = _to_text(value)
        return mapped

    def import_books(self, file_path):
        """Import books from JSON/CSV. Returns (bool success, summary message)."""
        records, error = self._load_records(file_path)
        if records is None:
            return False, error
        if not records:
            return False, "The file contains no records."
        added = 0
        failures = []
        for index, record in enumerate(records, start=1):
            if not isinstance(record, dict):
                failures.append(f"Row {index}: not an object")
                continue
            data = self._map_record(record, BOOK_IMPORT_ALIASES)
            ok, msg = book_service.add_book(
                book_name=data.get("BookName", ""),
                book_id=data.get("BookId", ""),
                auth=data.get("Auth", ""),
                category=data.get("Category") or None,
                publisher=data.get("Publisher") or None,
                publish_time=data.get("PublishTime") or None,
                num_storage=data.get("NumStorage") or 0)
            if ok:
                added += 1
            else:
                failures.append(f"Row {index}: {msg}")
        return self._summary("Book import", added, failures)

    def import_users(self, file_path):
        """Import regular user accounts from JSON/CSV. Returns (bool success, summary)."""
        records, error = self._load_records(file_path)
        if records is None:
            return False, error
        if not records:
            return False, "The file contains no records."
        added = 0
        failures = []
        for index, record in enumerate(records, start=1):
            if not isinstance(record, dict):
                failures.append(f"Row {index}: not an object")
                continue
            data = self._map_record(record, USER_IMPORT_ALIASES)
            ok, msg = user_service.register_user(
                data.get("StudentId", ""), data.get("Name", ""),
                data.get("Password", ""), data.get("tel") or None)
            if ok:
                added += 1
            else:
                failures.append(f"Row {index}: {msg}")
        return self._summary("User import", added, failures)

    @staticmethod
    def _summary(title, added, failures):
        message = f"{title} finished: {added} added, {len(failures)} failed."
        for line in failures[:5]:
            message += f"\n  - {line}"
        if len(failures) > 5:
            message += f"\n  ... and {len(failures) - 5} more."
        log_operation("IMPORT", "admin", f"{title}: added={added} failed={len(failures)}")
        return added > 0, message


data_service = DataService()
