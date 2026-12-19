"""Import and export of user and book data in JSON and CSV formats."""
import csv
import json
import os
from datetime import datetime

from config.settings import FILE_PATHS
from services.book_service import book_service
from services.user_service import user_service
from utils.logger import log_error, log_operation

BOOK_ALIASES = {
    "BookName": ("BookName", "title", "name"),
    "BookId": ("BookId", "book_id", "id", "isbn"),
    "Auth": ("Auth", "author", "Author"),
    "Category": ("Category", "category"),
    "Publisher": ("Publisher", "publisher"),
    "PublishTime": ("PublishTime", "publish_time", "publication_time"),
    "NumStorage": ("NumStorage", "stock", "num_storage", "stock_quantity"),
}

USER_ALIASES = {
    "StudentId": ("StudentId", "student_id", "id"),
    "Name": ("Name", "name"),
    "Password": ("Password", "password"),
    "tel": ("tel", "contact", "Tel"),
    "IsAdmin": ("IsAdmin", "is_admin", "admin"),
}

USER_EXPORT_FIELDS = ["StudentId", "Name", "IsAdmin", "tel", "CreateTime", "UpdateTime"]


def _operator():
    from services.auth_service import current_operator  # lazy import avoids circular dependency
    return current_operator()


def _stamp():
    return datetime.now().strftime("%Y%m%d_%H%M%S")


def _map_record(record, aliases):
    """Map a raw record onto canonical field names, accepting several key spellings."""
    result = {}
    for target, names in aliases.items():
        value = None
        for name in names:
            if name in record and record[name] is not None:
                value = record[name]
                break
        result[target] = "" if value is None else str(value).strip()
    return result


class DataIOManager:
    def _default_path(self, prefix, extension):
        os.makedirs(FILE_PATHS["export_dir"], exist_ok=True)
        return os.path.join(FILE_PATHS["export_dir"], f"{prefix}_{_stamp()}.{extension}")

    def export_users_csv(self, path=None):
        """Export user data (without password hashes) as CSV. Returns the path or None."""
        try:
            users = user_service.get_all_users()
            target = path or self._default_path("users_export", "csv")
            os.makedirs(os.path.dirname(os.path.abspath(target)), exist_ok=True)
            with open(target, "w", newline="", encoding="utf-8-sig") as handle:
                writer = csv.DictWriter(handle, fieldnames=USER_EXPORT_FIELDS, extrasaction="ignore")
                writer.writeheader()
                for user in users:
                    writer.writerow({key: user.get(key) for key in USER_EXPORT_FIELDS})
            log_operation("export_users", _operator(), f"rows={len(users)} file={target}")
            return target
        except (OSError, csv.Error) as exc:
            log_error("export_users", str(exc))
            return None

    def export_books_json(self, path=None):
        """Export book data as JSON. Returns the path or None."""
        try:
            books = book_service.get_all_books()
            target = path or self._default_path("books_export", "json")
            os.makedirs(os.path.dirname(os.path.abspath(target)), exist_ok=True)
            with open(target, "w", encoding="utf-8") as handle:
                json.dump(books, handle, ensure_ascii=False, indent=2, default=str)
            log_operation("export_books", _operator(), f"rows={len(books)} file={target}")
            return target
        except (OSError, TypeError, ValueError) as exc:
            log_error("export_books", str(exc))
            return None

    @staticmethod
    def _read_records(path):
        extension = os.path.splitext(path)[1].lower()
        if extension == ".json":
            with open(path, "r", encoding="utf-8-sig") as handle:
                data = json.load(handle)
            if isinstance(data, dict):
                data = [data]
            if not isinstance(data, list):
                raise ValueError("JSON file must contain a list of records.")
            return [item for item in data if isinstance(item, dict)]
        if extension == ".csv":
            with open(path, "r", newline="", encoding="utf-8-sig") as handle:
                return list(csv.DictReader(handle))
        raise ValueError("Unsupported file type. Use a .json or .csv file.")

    def _read_or_error(self, path):
        """Return (records, None) or (None, error message)."""
        if not path:
            return None, "No file path was provided."
        try:
            return self._read_records(path), None
        except FileNotFoundError:
            return None, f"File not found: {path}"
        except PermissionError:
            return None, "Permission denied while reading the file."
        except (json.JSONDecodeError, UnicodeDecodeError, csv.Error, ValueError) as exc:
            log_error("import_read", str(exc))
            return None, f"The file could not be parsed: {exc}"
        except OSError as exc:
            log_error("import_read", str(exc))
            return None, "The file could not be read."

    def import_books(self, path):
        """Import books from a JSON or CSV file. Returns (bool, message)."""
        records, error = self._read_or_error(path)
        if error:
            return False, error
        added, skipped, issues = 0, 0, []
        for index, record in enumerate(records, start=1):
            mapped = _map_record(record, BOOK_ALIASES)
            ok, msg = book_service.add_book(
                book_name=mapped["BookName"],
                book_id=mapped["BookId"],
                auth=mapped["Auth"],
                category=mapped["Category"] or None,
                publisher=mapped["Publisher"] or None,
                publish_time=mapped["PublishTime"] or None,
                num_storage=mapped["NumStorage"] or 0,
            )
            if ok:
                added += 1
            else:
                skipped += 1
                issues.append(f"record {index}: {msg}")
        log_operation("import_books", _operator(), f"added={added} skipped={skipped} file={path}")
        summary = f"Imported {added} book(s); skipped {skipped}."
        if issues:
            summary += " Examples: " + " | ".join(issues[:3])
        return True, summary

    def import_users(self, path):
        """Import users from a JSON or CSV file. Returns (bool, message)."""
        records, error = self._read_or_error(path)
        if error:
            return False, error
        added, skipped, issues = 0, 0, []
        for index, record in enumerate(records, start=1):
            mapped = _map_record(record, USER_ALIASES)
            ok, msg = user_service.register_user(
                mapped["StudentId"], mapped["Name"], mapped["Password"], mapped["tel"] or None)
            if ok:
                added += 1
                if mapped["IsAdmin"].lower() in ("1", "true", "yes", "y"):
                    user_service.set_user_role(mapped["StudentId"], True)
            else:
                skipped += 1
                issues.append(f"record {index}: {msg}")
        log_operation("import_users", _operator(), f"added={added} skipped={skipped} file={path}")
        summary = f"Imported {added} user(s); skipped {skipped}."
        if issues:
            summary += " Examples: " + " | ".join(issues[:3])
        return True, summary


data_io = DataIOManager()
