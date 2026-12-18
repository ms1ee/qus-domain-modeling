"""Import and export of user and book data in JSON and CSV formats."""
import csv
import datetime
import json
import os

from config.settings import FILE_PATHS
from services.book_service import book_service
from services.common import current_actor
from services.user_service import user_service
from utils.logger import log_error, log_operation

USER_EXPORT_FIELDS = ["StudentId", "Name", "IsAdmin", "tel", "CreateTime", "UpdateTime"]
BOOK_EXPORT_FIELDS = ["BookId", "BookName", "Auth", "Category", "Publisher", "PublishTime",
                      "NumStorage", "NumCanBorrow", "NumBookinged"]

USER_ALIASES = {
    "studentid": "StudentId", "id": "StudentId",
    "name": "Name",
    "password": "Password",
    "tel": "tel", "contact": "tel",
    "isadmin": "IsAdmin", "admin": "IsAdmin",
}

BOOK_ALIASES = {
    "bookid": "BookId", "id": "BookId", "isbn": "BookId",
    "bookname": "BookName", "title": "BookName", "name": "BookName",
    "auth": "Auth", "author": "Auth",
    "category": "Category",
    "publisher": "Publisher",
    "publishtime": "PublishTime", "publishdate": "PublishTime",
    "numstorage": "NumStorage", "stock": "NumStorage", "quantity": "NumStorage",
}


class DataService:
    """Export users/books and import users/books from JSON or CSV files."""

    def _default_path(self, base, extension):
        os.makedirs(FILE_PATHS["export_dir"], exist_ok=True)
        stamp = datetime.datetime.now().strftime("%Y%m%d_%H%M%S")
        return os.path.join(FILE_PATHS["export_dir"], f"{base}_{stamp}.{extension}")

    def _write_records(self, records, fields, target, fmt):
        try:
            os.makedirs(os.path.dirname(os.path.abspath(target)), exist_ok=True)
            if fmt == "csv":
                with open(target, "w", newline="", encoding="utf-8-sig") as handle:
                    writer = csv.DictWriter(handle, fieldnames=fields)
                    writer.writeheader()
                    writer.writerows(records)
            else:
                with open(target, "w", encoding="utf-8") as handle:
                    json.dump(records, handle, ensure_ascii=False, indent=2, default=str)
        except OSError as exc:
            log_error("EXPORT", f"{target}: {exc}")
            return None
        log_operation("EXPORT", current_actor(), f"{len(records)} record(s) written to {target}")
        return target

    def export_users(self, fmt="csv", path=None):
        """Export user data (passwords are never exported). Returns the file path or None."""
        fmt = (fmt or "csv").lower()
        if fmt not in ("csv", "json"):
            return None
        records = [{field: row.get(field) for field in USER_EXPORT_FIELDS} for row in user_service.get_all_users()]
        target = path or self._default_path("users", fmt)
        return self._write_records(records, USER_EXPORT_FIELDS, target, fmt)

    def export_books(self, fmt="json", path=None):
        """Export book data. Returns the file path or None."""
        fmt = (fmt or "json").lower()
        if fmt not in ("csv", "json"):
            return None
        records = [{field: row.get(field) for field in BOOK_EXPORT_FIELDS} for row in book_service.get_all_books()]
        target = path or self._default_path("books", fmt)
        return self._write_records(records, BOOK_EXPORT_FIELDS, target, fmt)

    @staticmethod
    def _load_records(path):
        """Read records from a JSON or CSV file. Returns (records, error_message)."""
        path = (path or "").strip().strip('"').strip("'")
        if not path:
            return None, "File path cannot be empty."
        if not os.path.isfile(path):
            return None, f"File not found: {path}"
        extension = os.path.splitext(path)[1].lower()
        try:
            if extension == ".json":
                with open(path, encoding="utf-8-sig") as handle:
                    data = json.load(handle)
                if isinstance(data, dict):
                    for key in ("users", "books", "records", "data"):
                        if isinstance(data.get(key), list):
                            data = data[key]
                            break
                if not isinstance(data, list):
                    return None, "JSON file must contain a list of records."
            elif extension == ".csv":
                with open(path, newline="", encoding="utf-8-sig") as handle:
                    data = list(csv.DictReader(handle))
            else:
                return None, "Unsupported file format. Use a .json or .csv file."
        except FileNotFoundError:
            return None, f"File not found: {path}"
        except PermissionError:
            return None, "Permission denied while reading the file."
        except (ValueError, csv.Error) as exc:
            log_error("IMPORT", f"parse error in {path}: {exc}")
            return None, f"Could not parse the file: {exc}"
        except OSError as exc:
            log_error("IMPORT", f"{path}: {exc}")
            return None, f"File error: {exc}"
        return data, None

    @staticmethod
    def _normalize(raw, aliases):
        result = {}
        if not isinstance(raw, dict):
            return result
        for key, value in raw.items():
            canonical = aliases.get(str(key).strip().lower().replace("_", "").replace(" ", ""))
            if canonical is None:
                continue
            if value is None:
                result[canonical] = None
            elif isinstance(value, str):
                result[canonical] = value.strip()
            else:
                result[canonical] = str(value)
        return result

    @staticmethod
    def _summary(kind, added, failures):
        message = f"Imported {added} {kind}; {len(failures)} record(s) failed."
        for failure in failures[:5]:
            message += f"\n  - {failure}"
        if len(failures) > 5:
            message += f"\n  ... and {len(failures) - 5} more (see the system log)."
        log_operation("IMPORT", current_actor(), f"{kind}: added={added} failed={len(failures)}")
        return message

    def import_books(self, path):
        """Import books from a JSON or CSV file. Returns (bool, message)."""
        records, error = self._load_records(path)
        if error:
            return False, error
        added, failures = 0, []
        for index, raw in enumerate(records, start=1):
            data = self._normalize(raw, BOOK_ALIASES)
            ok, message = book_service.add_book(
                book_name=data.get("BookName"),
                book_id=data.get("BookId"),
                auth=data.get("Auth"),
                category=data.get("Category"),
                publisher=data.get("Publisher"),
                publish_time=data.get("PublishTime"),
                num_storage=data.get("NumStorage") or "0")
            if ok:
                added += 1
            else:
                failures.append(f"record {index}: {message}")
        return True, self._summary("book(s)", added, failures)

    def import_users(self, path):
        """Import users from a JSON or CSV file (plain-text passwords are hashed on import)."""
        records, error = self._load_records(path)
        if error:
            return False, error
        added, failures = 0, []
        for index, raw in enumerate(records, start=1):
            data = self._normalize(raw, USER_ALIASES)
            ok, message = user_service.register_user(
                data.get("StudentId"), data.get("Name"), data.get("Password"), data.get("tel") or None)
            if not ok:
                failures.append(f"record {index}: {message}")
                continue
            added += 1
            flag = str(data.get("IsAdmin") or "0").strip().lower()
            if flag in ("1", "true", "yes", "y"):
                user_service.set_user_role(data["StudentId"], True)
        return True, self._summary("user(s)", added, failures)


data_service = DataService()
