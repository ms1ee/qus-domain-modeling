"""Import and export of user and book data in JSON and CSV formats."""
import csv
import json
import os

from services.book_service import book_service
from services.user_service import user_service
from utils.logger import log_error, log_operation

BOOK_EXPORT_FIELDS = ["BookName", "BookId", "Auth", "Category", "Publisher", "PublishTime",
                      "NumStorage", "NumCanBorrow", "NumBookinged"]
USER_EXPORT_FIELDS = ["StudentId", "Name", "IsAdmin", "tel", "CreateTime", "UpdateTime"]

FIELD_ALIASES = {
    "BookName": ("BookName", "book_name", "title"),
    "BookId": ("BookId", "book_id", "isbn", "id"),
    "Auth": ("Auth", "author"),
    "Category": ("Category", "category"),
    "Publisher": ("Publisher", "publisher"),
    "PublishTime": ("PublishTime", "publish_time", "publish_date"),
    "NumStorage": ("NumStorage", "stock", "num_storage", "quantity"),
    "StudentId": ("StudentId", "student_id", "id"),
    "Name": ("Name", "name"),
    "Password": ("Password", "password"),
    "IsAdmin": ("IsAdmin", "is_admin", "admin", "role"),
    "tel": ("tel", "contact", "phone"),
}


def _get(record, field):
    lowered = {str(key).strip().lower(): value for key, value in record.items() if key is not None}
    for alias in FIELD_ALIASES[field]:
        if alias.lower() in lowered:
            value = lowered[alias.lower()]
            if value is None:
                return None
            text = str(value).strip()
            return text or None
    return None


def _file_error_message(exc, path):
    if isinstance(exc, FileNotFoundError):
        return f"File not found: {path}"
    if isinstance(exc, PermissionError):
        return f"Permission denied when accessing: {path}"
    if isinstance(exc, (json.JSONDecodeError, UnicodeDecodeError, csv.Error, ValueError)):
        return f"The file could not be parsed: {exc}"
    return f"Unable to access file {path}: {exc}"


def _read_records(path):
    ext = os.path.splitext(path)[1].lower()
    if ext not in (".json", ".csv"):
        raise ValueError("Unsupported file format. Use a .json or .csv file.")
    with open(path, "r", encoding="utf-8-sig", newline="") as handle:
        if ext == ".csv":
            return list(csv.DictReader(handle))
        data = json.load(handle)
    if isinstance(data, list):
        return data
    if isinstance(data, dict):
        for value in data.values():
            if isinstance(value, list):
                return value
    raise ValueError("JSON must contain a list of records.")


def _write_records(path, rows, fields):
    ext = os.path.splitext(path)[1].lower()
    if ext not in (".json", ".csv"):
        return False, "Unsupported file format. Use a .json or .csv file name."
    directory = os.path.dirname(os.path.abspath(path))
    os.makedirs(directory, exist_ok=True)
    with open(path, "w", encoding="utf-8", newline="") as handle:
        if ext == ".csv":
            writer = csv.DictWriter(handle, fieldnames=fields, extrasaction="ignore")
            writer.writeheader()
            for row in rows:
                writer.writerow({key: ("" if row.get(key) is None else row.get(key)) for key in fields})
        else:
            json.dump([{key: row.get(key) for key in fields} for row in rows],
                      handle, ensure_ascii=False, indent=2, default=str)
    return True, f"Exported {len(rows)} record(s) to {path}."


class DataIOService:
    def export_books(self, file_path):
        """Export book data. JSON is the standard format; CSV is also supported."""
        try:
            rows = book_service.get_all_books()
            ok, message = _write_records(file_path, rows, BOOK_EXPORT_FIELDS)
        except (OSError, ValueError) as exc:
            log_error("export books", str(exc))
            return False, _file_error_message(exc, file_path)
        except Exception as exc:
            log_error("export books", repr(exc))
            return False, "Book export failed due to an unexpected error."
        if ok:
            log_operation("export books", "admin", message)
        return ok, message

    def export_users(self, file_path):
        """Export user data (password hashes are never exported)."""
        try:
            rows = user_service.get_all_users()
            ok, message = _write_records(file_path, rows, USER_EXPORT_FIELDS)
        except (OSError, ValueError) as exc:
            log_error("export users", str(exc))
            return False, _file_error_message(exc, file_path)
        except Exception as exc:
            log_error("export users", repr(exc))
            return False, "User export failed due to an unexpected error."
        if ok:
            log_operation("export users", "admin", message)
        return ok, message

    def import_books(self, file_path):
        """Import books from a JSON or CSV file. Returns (success, summary message)."""
        try:
            records = _read_records(file_path)
        except (OSError, ValueError, csv.Error) as exc:
            log_error("import books", str(exc))
            return False, _file_error_message(exc, file_path)
        added, failed = 0, []
        for index, record in enumerate(records, start=1):
            if not isinstance(record, dict):
                failed.append(f"record {index}: not an object")
                continue
            book_id = _get(record, "BookId") or ""
            ok, message = book_service.add_book(
                _get(record, "BookName") or "",
                book_id,
                _get(record, "Auth") or "",
                _get(record, "Category"),
                _get(record, "Publisher"),
                _get(record, "PublishTime"),
                _get(record, "NumStorage") or "0",
            )
            if ok:
                added += 1
            else:
                failed.append(f"record {index} ({book_id or 'no ID'}): {message}")
        summary = _summarize("book", added, failed)
        log_operation("import books", "admin", summary)
        return (added > 0 or not failed), summary

    def import_users(self, file_path):
        """Import users from a JSON or CSV file. Passwords may be plaintext or MD5 hashes."""
        try:
            records = _read_records(file_path)
        except (OSError, ValueError, csv.Error) as exc:
            log_error("import users", str(exc))
            return False, _file_error_message(exc, file_path)
        added, failed = 0, []
        for index, record in enumerate(records, start=1):
            if not isinstance(record, dict):
                failed.append(f"record {index}: not an object")
                continue
            student_id = _get(record, "StudentId") or ""
            password = _get(record, "Password")
            if password is None:
                failed.append(f"record {index} ({student_id or 'no ID'}): missing password")
                continue
            role = (_get(record, "IsAdmin") or "0").lower()
            ok, message = user_service.import_user(
                student_id,
                _get(record, "Name") or "",
                password,
                _get(record, "tel"),
                1 if role in ("1", "true", "yes", "y", "admin") else 0,
            )
            if ok:
                added += 1
            else:
                failed.append(f"record {index} ({student_id or 'no ID'}): {message}")
        summary = _summarize("user", added, failed)
        log_operation("import users", "admin", summary)
        return (added > 0 or not failed), summary


def _summarize(kind, added, failed):
    text = f"Imported {added} {kind}(s); {len(failed)} record(s) failed."
    if failed:
        details = "; ".join(failed[:10])
        if len(failed) > 10:
            details += f"; ... and {len(failed) - 10} more"
        text += f" Details: {details}"
    return text


data_io_service = DataIOService()
