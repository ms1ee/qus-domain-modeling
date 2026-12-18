"""Import and export: users (CSV export, JSON/CSV import) and books (JSON export, JSON/CSV import)."""
import csv
import json
import os
from datetime import datetime

from config.settings import DEFAULT_IMPORT_PASSWORD, FILE_PATHS
from services.auth_service import auth_service
from services.book_service import book_service
from services.user_service import user_service
from utils.logger import log_error, log_operation

USER_EXPORT_FIELDS = ["StudentId", "Name", "IsAdmin", "tel", "CreateTime", "UpdateTime"]
BOOK_EXPORT_FIELDS = ["BookName", "BookId", "Auth", "Category", "Publisher",
                      "PublishTime", "NumStorage", "NumCanBorrow", "NumBookinged"]
MAX_REPORTED_ERRORS = 5


def describe_os_error(exc):
    """Friendly message for file-system exceptions."""
    if isinstance(exc, FileNotFoundError):
        return "File not found. Please check the path."
    if isinstance(exc, PermissionError):
        return "Permission denied when accessing the file."
    return f"File operation failed: {exc.strerror or exc}"


def _default_export_path(name, extension):
    os.makedirs(FILE_PATHS["export_dir"], exist_ok=True)
    stamp = datetime.now().strftime("%Y%m%d_%H%M%S")
    return os.path.join(FILE_PATHS["export_dir"], f"{name}_{stamp}.{extension}")


def _pick(record, *names, default=None):
    """Find a value by case-insensitive key name, ignoring underscores and spaces."""
    normalized = {}
    for key, value in record.items():
        if key is None:
            continue
        normalized[str(key).strip().lower().replace("_", "").replace(" ", "")] = value
    for name in names:
        value = normalized.get(name.lower().replace("_", "").replace(" ", ""))
        if value is not None and str(value).strip() != "":
            return value
    return default


def _truthy(value):
    return str(value).strip().lower() in ("1", "true", "yes", "y")


def _read_records(path):
    """Read a JSON or CSV file into a list of dictionaries."""
    extension = os.path.splitext(path)[1].lower()
    if extension == ".json":
        with open(path, "r", encoding="utf-8") as handle:
            data = json.load(handle)
        if isinstance(data, dict):
            found = None
            for key in ("books", "users", "records", "data"):
                if isinstance(data.get(key), list):
                    found = data[key]
                    break
            if found is None:
                raise ValueError("JSON object must contain a list of records (e.g. 'books' or 'users').")
            data = found
        if not isinstance(data, list):
            raise ValueError("JSON file must contain a list of records.")
        return [item for item in data if isinstance(item, dict)]
    if extension == ".csv":
        with open(path, "r", encoding="utf-8-sig", newline="") as handle:
            return list(csv.DictReader(handle))
    raise ValueError("Unsupported file type. Please use a .json or .csv file.")


def _summary(kind, success_count, errors):
    message = f"Imported {success_count} {kind}(s); {len(errors)} record(s) skipped."
    if errors:
        message += " First issues: " + "; ".join(errors[:MAX_REPORTED_ERRORS])
    return success_count > 0, message


class DataService:
    """Import/export operations used by the data management menu."""

    def export_users_csv(self, file_path=None):
        try:
            users = user_service.get_all_users()
            path = file_path or _default_export_path("users_export", "csv")
            with open(path, "w", encoding="utf-8-sig", newline="") as handle:
                writer = csv.DictWriter(handle, fieldnames=USER_EXPORT_FIELDS, extrasaction="ignore")
                writer.writeheader()
                writer.writerows(users)
        except OSError as exc:
            log_error("EXPORT_USERS", str(exc))
            return False, describe_os_error(exc)
        except csv.Error as exc:
            log_error("EXPORT_USERS", str(exc))
            return False, f"CSV error: {exc}"
        log_operation("EXPORT_USERS", auth_service.current_user, f"Exported {len(users)} users to {path}")
        return True, f"Exported {len(users)} user(s) to {path}"

    def export_books_json(self, file_path=None):
        try:
            books = [{key: book.get(key) for key in BOOK_EXPORT_FIELDS} for book in book_service.get_all_books()]
            path = file_path or _default_export_path("books_export", "json")
            with open(path, "w", encoding="utf-8") as handle:
                json.dump(books, handle, ensure_ascii=False, indent=2)
        except OSError as exc:
            log_error("EXPORT_BOOKS", str(exc))
            return False, describe_os_error(exc)
        except (TypeError, ValueError) as exc:
            log_error("EXPORT_BOOKS", str(exc))
            return False, f"Export failed: {exc}"
        log_operation("EXPORT_BOOKS", auth_service.current_user, f"Exported {len(books)} books to {path}")
        return True, f"Exported {len(books)} book(s) to {path}"

    def import_books(self, file_path):
        try:
            records = _read_records(file_path)
        except (OSError, ValueError, csv.Error) as exc:
            log_error("IMPORT_BOOKS", str(exc))
            message = describe_os_error(exc) if isinstance(exc, OSError) else str(exc)
            return False, message
        if not records:
            return False, "No valid records were found in the file."
        added = 0
        errors = []
        for index, record in enumerate(records, start=1):
            ok, msg = book_service.add_book(
                book_name=_pick(record, "BookName", "title", "book_name", default=""),
                book_id=_pick(record, "BookId", "book_id", "id", default=""),
                auth=_pick(record, "Auth", "author", default=""),
                category=_pick(record, "Category"),
                publisher=_pick(record, "Publisher"),
                publish_time=_pick(record, "PublishTime", "publish_time"),
                num_storage=_pick(record, "NumStorage", "stock", "num_storage", "quantity", default=0),
            )
            if ok:
                added += 1
            else:
                errors.append(f"record {index}: {msg}")
        log_operation("IMPORT_BOOKS", auth_service.current_user, f"Imported {added} books from {file_path}")
        return _summary("book", added, errors)

    def import_users(self, file_path):
        try:
            records = _read_records(file_path)
        except (OSError, ValueError, csv.Error) as exc:
            log_error("IMPORT_USERS", str(exc))
            message = describe_os_error(exc) if isinstance(exc, OSError) else str(exc)
            return False, message
        if not records:
            return False, "No valid records were found in the file."
        added = 0
        errors = []
        for index, record in enumerate(records, start=1):
            sid = str(_pick(record, "StudentId", "student_id", "id", default="")).strip()
            name = str(_pick(record, "Name", default="")).strip()
            password = str(_pick(record, "Password", default=DEFAULT_IMPORT_PASSWORD))
            tel = _pick(record, "tel", "contact")
            ok, msg = user_service.register_user(sid, name, password, None if tel is None else str(tel))
            if not ok:
                errors.append(f"record {index}: {msg}")
                continue
            added += 1
            if _truthy(_pick(record, "IsAdmin", "is_admin", default=0)):
                promoted, promote_msg = user_service.set_admin_flag(sid, True)
                if not promoted:
                    errors.append(f"record {index}: {promote_msg}")
        log_operation("IMPORT_USERS", auth_service.current_user, f"Imported {added} users from {file_path}")
        return _summary("user", added, errors)


data_service = DataService()
