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

BOOK_FIELD_ALIASES = {
    "book_name": ("bookname", "title", "name"),
    "book_id": ("bookid", "id", "isbn"),
    "author": ("auth", "author"),
    "category": ("category",),
    "publisher": ("publisher",),
    "publish_time": ("publishtime", "publishdate"),
    "num_storage": ("numstorage", "stock", "quantity"),
}

USER_FIELD_ALIASES = {
    "student_id": ("studentid", "id"),
    "name": ("name",),
    "password": ("password",),
    "tel": ("tel", "contact"),
    "is_admin": ("isadmin", "admin"),
}

USER_EXPORT_FIELDS = ["StudentId", "Name", "IsAdmin", "tel", "CreateTime"]


def _actor():
    user = auth_service.current_user
    return user.student_id if user is not None else "system"


def _normalise_keys(record):
    return {str(key).strip().lower().replace("_", "").replace(" ", ""): value for key, value in record.items()}


def _pick(normalised, aliases):
    for alias in aliases:
        if alias in normalised:
            value = normalised[alias]
            if value is None:
                return None
            text = str(value).strip()
            return text or None
    return None


def _default_path(name, extension):
    os.makedirs(FILE_PATHS["export_dir"], exist_ok=True)
    stamp = datetime.datetime.now().strftime("%Y%m%d_%H%M%S")
    return os.path.join(FILE_PATHS["export_dir"], f"{name}_{stamp}.{extension}")


class DataIOService:
    """Exports user/book data and imports records from JSON or CSV files."""

    # ---------- export ----------
    def export_users_csv(self, path=None):
        """Export user data as CSV (passwords are never exported)."""
        target = path or _default_path("users", "csv")
        try:
            os.makedirs(os.path.dirname(os.path.abspath(target)), exist_ok=True)
            users = user_service.get_all_users()
            with open(target, "w", encoding="utf-8-sig", newline="") as handle:
                writer = csv.DictWriter(handle, fieldnames=USER_EXPORT_FIELDS)
                writer.writeheader()
                for user in users:
                    writer.writerow({
                        "StudentId": user.student_id,
                        "Name": user.name,
                        "IsAdmin": user.is_admin,
                        "tel": user.tel or "",
                        "CreateTime": user.create_time or "",
                    })
        except PermissionError:
            log_error("EXPORT_USERS", f"permission denied: {target}")
            return False, "Export failed: permission denied for the target file."
        except OSError as exc:
            log_error("EXPORT_USERS", str(exc))
            return False, "Export failed: the file could not be written."
        log_operation("EXPORT_USERS", _actor(), f"{len(users)} records to {target}")
        return True, f"Exported {len(users)} user record(s) to {target}."

    def export_books_json(self, path=None):
        """Export book data as JSON."""
        target = path or _default_path("books", "json")
        books = book_service.get_all_books()
        return self._write_json(target, [book.to_export_dict() for book in books], "EXPORT_BOOKS")

    def _write_json(self, target, payload, operation):
        try:
            os.makedirs(os.path.dirname(os.path.abspath(target)), exist_ok=True)
            with open(target, "w", encoding="utf-8") as handle:
                json.dump(payload, handle, ensure_ascii=False, indent=2)
        except PermissionError:
            log_error(operation, f"permission denied: {target}")
            return False, "Export failed: permission denied for the target file."
        except OSError as exc:
            log_error(operation, str(exc))
            return False, "Export failed: the file could not be written."
        log_operation(operation, _actor(), f"{len(payload)} records to {target}")
        return True, f"Exported {len(payload)} record(s) to {target}."

    # ---------- import ----------
    def _read_records(self, path):
        """Return (records, error). records is None when reading fails."""
        if not path:
            return None, "No file path was provided."
        extension = os.path.splitext(path)[1].lower()
        if extension not in (".json", ".csv"):
            return None, "Unsupported file type. Use a .json or .csv file."
        try:
            if extension == ".json":
                with open(path, "r", encoding="utf-8-sig") as handle:
                    data = json.load(handle)
                if isinstance(data, dict):
                    container = None
                    for key in ("books", "users", "data", "records", "items"):
                        if isinstance(data.get(key), list):
                            container = data[key]
                            break
                    if container is None:
                        return None, "JSON object does not contain a list of records."
                    data = container
                if not isinstance(data, list):
                    return None, "JSON file must contain a list of records."
                records = [item for item in data if isinstance(item, dict)]
            else:
                with open(path, "r", encoding="utf-8-sig", newline="") as handle:
                    records = list(csv.DictReader(handle))
        except FileNotFoundError:
            return None, f"File not found: {path}"
        except PermissionError:
            return None, "Permission denied while reading the file."
        except json.JSONDecodeError:
            return None, "The JSON file is malformed."
        except (UnicodeDecodeError, csv.Error):
            return None, "The file could not be parsed. Check its encoding and format."
        except OSError as exc:
            log_error("IMPORT_READ", str(exc))
            return None, "The file could not be read."
        if not records:
            return None, "The file contains no valid records."
        return records, ""

    def import_books(self, path):
        """Import books from JSON or CSV. Returns (success, summary)."""
        records, error = self._read_records(path)
        if records is None:
            return False, error
        imported = 0
        problems = []
        for index, record in enumerate(records, start=1):
            fields = _normalise_keys(record)
            values = {key: _pick(fields, aliases) for key, aliases in BOOK_FIELD_ALIASES.items()}
            ok, message = book_service.add_book(
                book_name=values["book_name"] or "",
                book_id=values["book_id"] or "",
                auth=values["author"] or "",
                category=values["category"],
                publisher=values["publisher"],
                publish_time=values["publish_time"],
                num_storage=values["num_storage"] or "0",
            )
            if ok:
                imported += 1
            elif len(problems) < 5:
                problems.append(f"record {index}: {message}")
        skipped = len(records) - imported
        log_operation("IMPORT_BOOKS", _actor(), f"imported={imported} skipped={skipped} file={path}")
        summary = f"Imported {imported} book(s), skipped {skipped}."
        if problems:
            summary += " Problems: " + "; ".join(problems)
        return imported > 0, summary

    def import_users(self, path):
        """Import users from JSON or CSV. Returns (success, summary)."""
        records, error = self._read_records(path)
        if records is None:
            return False, error
        imported = 0
        problems = []
        for index, record in enumerate(records, start=1):
            fields = _normalise_keys(record)
            values = {key: _pick(fields, aliases) for key, aliases in USER_FIELD_ALIASES.items()}
            ok, message = user_service.register_user(
                values["student_id"] or "",
                values["name"] or "",
                values["password"] or "",
                values["tel"],
            )
            if ok:
                imported += 1
                if (values["is_admin"] or "").lower() in ("1", "true", "yes", "y"):
                    user_service.set_user_role(values["student_id"], True)
            elif len(problems) < 5:
                problems.append(f"record {index}: {message}")
        skipped = len(records) - imported
        log_operation("IMPORT_USERS", _actor(), f"imported={imported} skipped={skipped} file={path}")
        summary = f"Imported {imported} user(s), skipped {skipped}."
        if problems:
            summary += " Problems: " + "; ".join(problems)
        return imported > 0, summary


data_io_service = DataIOService()
