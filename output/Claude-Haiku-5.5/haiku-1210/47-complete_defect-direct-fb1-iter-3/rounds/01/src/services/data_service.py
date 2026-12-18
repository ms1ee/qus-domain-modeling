"""Batch import and export of users and books in JSON and CSV formats."""
import csv
import json
import os
import re

from services.book_service import BOOK_COLUMNS, book_service  # noqa: F401
from services.circulation_utils import current_actor
from services.user_service import user_service
from utils.logger import log_error, log_operation

USER_EXPORT_FIELDS = ["StudentId", "Name", "IsAdmin", "tel", "CreateTime", "UpdateTime"]
BOOK_EXPORT_FIELDS = ["BookName", "BookId", "Auth", "Category", "Publisher", "PublishTime",
                      "NumStorage", "NumCanBorrow", "NumBookinged"]
MAX_REPORTED_ERRORS = 5


def _normalize_key(key):
    return re.sub(r"[\s_\-]", "", str(key)).lower()


def _pick(record, *names):
    """Return the first non-empty value among the given (normalized) field names."""
    for name in names:
        value = record.get(name)
        if value is not None and str(value).strip() != "":
            return str(value).strip()
    return ""


def _to_bool(text):
    return str(text).strip().lower() in ("1", "true", "yes", "y", "admin")


def _ensure_parent(path):
    os.makedirs(os.path.dirname(os.path.abspath(path)), exist_ok=True)


def _summarize(kind, ok_count, errors):
    message = f"Imported {ok_count} {kind}(s); {len(errors)} record(s) skipped."
    if errors:
        message += "\n" + "\n".join(errors[:MAX_REPORTED_ERRORS])
        if len(errors) > MAX_REPORTED_ERRORS:
            message += f"\n... and {len(errors) - MAX_REPORTED_ERRORS} more."
    return message


class DataService:
    def _load_records(self, path):
        """Read records from a JSON or CSV file. Returns (records | None, error message)."""
        if not path or not os.path.isfile(path):
            return None, "File not found. Please check the path."
        ext = os.path.splitext(path)[1].lower()
        try:
            if ext == ".json":
                with open(path, "r", encoding="utf-8") as handle:
                    data = json.load(handle)
                if isinstance(data, dict):
                    for key in ("users", "books", "records", "data", "items"):
                        if isinstance(data.get(key), list):
                            data = data[key]
                            break
                if not isinstance(data, list):
                    return None, "JSON file must contain a list of records."
                records = [
                    {_normalize_key(k): v for k, v in item.items()}
                    for item in data if isinstance(item, dict)
                ]
                return records, ""
            if ext == ".csv":
                with open(path, "r", newline="", encoding="utf-8-sig") as handle:
                    reader = csv.DictReader(handle)
                    records = [
                        {_normalize_key(k): (v.strip() if isinstance(v, str) else v)
                         for k, v in row.items() if k is not None}
                        for row in reader
                    ]
                return records, ""
            return None, "Unsupported file format. Please use a .json or .csv file."
        except FileNotFoundError:
            return None, "File not found. Please check the path."
        except PermissionError:
            return None, "Permission denied while reading the file."
        except (json.JSONDecodeError, UnicodeDecodeError):
            return None, "The file content is malformed and could not be parsed."
        except (OSError, csv.Error) as exc:
            log_error("IMPORT_READ", str(exc))
            return None, "Unable to read the file."

    def export_users_csv(self, path):
        try:
            users = user_service.get_all_users()
            _ensure_parent(path)
            with open(path, "w", newline="", encoding="utf-8-sig") as handle:
                writer = csv.DictWriter(handle, fieldnames=USER_EXPORT_FIELDS, extrasaction="ignore")
                writer.writeheader()
                for user in users:
                    writer.writerow(user)
        except PermissionError:
            return False, "Permission denied while writing the export file."
        except OSError as exc:
            log_error("EXPORT_USERS", str(exc))
            return False, "Export failed: the file could not be written."
        log_operation("EXPORT_USERS", current_actor(), f"Exported {len(users)} users to {path}")
        return True, f"Exported {len(users)} user record(s) to {path}."

    def export_books_json(self, path):
        try:
            books = book_service.get_all_books()
            records = [{key: book.get(key) for key in BOOK_EXPORT_FIELDS} for book in books]
            _ensure_parent(path)
            with open(path, "w", encoding="utf-8") as handle:
                json.dump(records, handle, ensure_ascii=False, indent=2, default=str)
        except PermissionError:
            return False, "Permission denied while writing the export file."
        except OSError as exc:
            log_error("EXPORT_BOOKS", str(exc))
            return False, "Export failed: the file could not be written."
        log_operation("EXPORT_BOOKS", current_actor(), f"Exported {len(records)} books to {path}")
        return True, f"Exported {len(records)} book record(s) to {path}."

    def import_users(self, path):
        records, error = self._load_records(path)
        if records is None:
            return False, error
        ok_count, errors = 0, []
        for index, record in enumerate(records, start=1):
            sid = _pick(record, "studentid", "id")
            name = _pick(record, "name")
            password = _pick(record, "password")
            tel = _pick(record, "tel", "contact", "phone", "email") or None
            is_admin = _to_bool(_pick(record, "isadmin", "admin"))
            success, message = user_service.register_user(sid, name, password, tel)
            if success:
                ok_count += 1
                if is_admin:
                    user_service.set_permission(sid, True)
            else:
                errors.append(f"Record {index}: {message}")
        log_operation("IMPORT_USERS", current_actor(), f"Imported {ok_count} users from {path}")
        return True, _summarize("user", ok_count, errors)

    def import_books(self, path):
        records, error = self._load_records(path)
        if records is None:
            return False, error
        ok_count, errors = 0, []
        for index, record in enumerate(records, start=1):
            stock = _pick(record, "numstorage", "stock", "quantity") or "0"
            success, message = book_service.add_book(
                _pick(record, "bookname", "title"),
                _pick(record, "bookid", "isbn", "id"),
                _pick(record, "auth", "author"),
                _pick(record, "category") or None,
                _pick(record, "publisher") or None,
                _pick(record, "publishtime", "publishdate") or None,
                stock,
            )
            if success:
                ok_count += 1
            else:
                errors.append(f"Record {index}: {message}")
        log_operation("IMPORT_BOOKS", current_actor(), f"Imported {ok_count} books from {path}")
        return True, _summarize("book", ok_count, errors)


data_service = DataService()
