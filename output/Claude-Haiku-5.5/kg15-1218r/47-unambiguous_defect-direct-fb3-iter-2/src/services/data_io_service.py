"""Batch import and export of user and book data (CSV and JSON)."""
import csv
import datetime
import json
import os

from config import settings
from services.book_service import book_service
from services.user_service import user_service
from utils.logger import log_operation, log_error

USER_EXPORT_FIELDS = ["StudentId", "Name", "IsAdmin", "tel", "CreateTime", "UpdateTime"]
BOOK_EXPORT_FIELDS = ["BookName", "BookId", "Auth", "Category", "Publisher",
                      "PublishTime", "NumStorage", "NumCanBorrow", "NumBookinged"]


def _stamp():
    return datetime.datetime.now().strftime("%Y%m%d_%H%M%S")


def _output_path(file_path, prefix, extension):
    if file_path and str(file_path).strip():
        return str(file_path).strip()
    return os.path.join(settings.FILE_PATHS["export_dir"], f"{prefix}_{_stamp()}.{extension}")


def _lower_keys(record):
    return {str(key).strip().lower(): value for key, value in record.items() if key is not None}


def _pick(record, *names):
    """Return the first non-empty value among the given (case-insensitive) keys."""
    for name in names:
        value = record.get(name.lower())
        if value is not None and str(value).strip() != "":
            return value
    return None


class DataIOService:
    """Exports users (CSV) and books (JSON/CSV); imports users and books from JSON or CSV."""

    def export_users_csv(self, file_path=None):
        """Export users as CSV without password hashes. Returns the file path or None."""
        try:
            path = _output_path(file_path, "users", "csv")
            os.makedirs(os.path.dirname(os.path.abspath(path)), exist_ok=True)
            users = user_service.get_all_users()
            with open(path, "w", newline="", encoding="utf-8-sig") as handle:
                writer = csv.DictWriter(handle, fieldnames=USER_EXPORT_FIELDS, extrasaction="ignore")
                writer.writeheader()
                writer.writerows(users)
        except (OSError, csv.Error) as exc:
            log_error("export_users_csv", str(exc))
            return None
        log_operation("export_users", "admin", f"path={path} count={len(users)}")
        return path

    def export_books_json(self, file_path=None):
        return self._export_books(file_path, "json")

    def export_books_csv(self, file_path=None):
        return self._export_books(file_path, "csv")

    def _export_books(self, file_path, fmt):
        try:
            path = _output_path(file_path, "books", fmt)
            os.makedirs(os.path.dirname(os.path.abspath(path)), exist_ok=True)
            rows = [{field: book.get(field) for field in BOOK_EXPORT_FIELDS}
                    for book in book_service.get_all_books()]
            if fmt == "json":
                with open(path, "w", encoding="utf-8") as handle:
                    json.dump(rows, handle, ensure_ascii=False, indent=2)
            else:
                with open(path, "w", newline="", encoding="utf-8-sig") as handle:
                    writer = csv.DictWriter(handle, fieldnames=BOOK_EXPORT_FIELDS, extrasaction="ignore")
                    writer.writeheader()
                    writer.writerows(rows)
        except (OSError, csv.Error, TypeError, ValueError) as exc:
            log_error(f"export_books_{fmt}", str(exc))
            return None
        log_operation("export_books", "admin", f"path={path} format={fmt}")
        return path

    def _read_records(self, file_path):
        """Read JSON or CSV records. Returns (records or None, error message)."""
        path = "" if file_path is None else str(file_path).strip()
        if not path:
            return None, "No file path was given."
        extension = os.path.splitext(path)[1].lower()
        if extension not in (".json", ".csv"):
            return None, "Unsupported file type. Use a .json or .csv file."
        try:
            if extension == ".json":
                with open(path, "r", encoding="utf-8-sig") as handle:
                    data = json.load(handle)
                if isinstance(data, dict):
                    data = next((data[key] for key in ("books", "users", "records", "data")
                                 if isinstance(data.get(key), list)), None)
                if not isinstance(data, list):
                    return None, "The JSON file must contain a list of records."
                records = [item for item in data if isinstance(item, dict)]
            else:
                with open(path, "r", encoding="utf-8-sig", newline="") as handle:
                    records = list(csv.DictReader(handle))
        except FileNotFoundError:
            log_error("read_records", f"file not found: {path}")
            return None, f"File not found: {path}"
        except PermissionError:
            log_error("read_records", f"permission denied: {path}")
            return None, f"Permission denied when reading: {path}"
        except (OSError, ValueError, csv.Error) as exc:
            log_error("read_records", str(exc))
            return None, f"Could not read the file: {exc}"
        return [_lower_keys(record) for record in records], ""

    def import_books(self, file_path):
        records, error = self._read_records(file_path)
        if records is None:
            return False, error
        added, errors = 0, []
        for index, record in enumerate(records, start=1):
            stock = _pick(record, "numstorage", "stock", "num_storage")
            ok, msg = book_service.add_book(
                _pick(record, "bookname", "title", "name") or "",
                _pick(record, "bookid", "book_id", "id", "isbn") or "",
                _pick(record, "auth", "author") or "",
                _pick(record, "category"),
                _pick(record, "publisher"),
                _pick(record, "publishtime", "publish_time", "publication_time"),
                stock if stock is not None else 0,
            )
            if ok:
                added += 1
            else:
                errors.append(f"record {index}: {msg}")
        log_operation("import_books", "admin", f"file={file_path} added={added} skipped={len(errors)}")
        summary = f"Import finished: {added} book(s) added, {len(errors)} skipped."
        if errors:
            summary += "\n  " + "\n  ".join(errors[:5])
            if len(errors) > 5:
                summary += f"\n  ... and {len(errors) - 5} more."
        return True, summary

    def import_users(self, file_path):
        records, error = self._read_records(file_path)
        if records is None:
            return False, error
        added, errors = 0, []
        for index, record in enumerate(records, start=1):
            sid = str(_pick(record, "studentid", "student_id", "id") or "")
            ok, msg = user_service.register_user(
                sid,
                _pick(record, "name") or "",
                _pick(record, "password") or "",
                _pick(record, "tel", "contact", "phone", "email"),
            )
            if not ok:
                errors.append(f"record {index}: {msg}")
                continue
            added += 1
            flag = str(_pick(record, "isadmin", "is_admin", "admin") or "").strip().lower()
            if flag in ("1", "true", "yes", "y", "admin"):
                user_service.set_admin_flag(sid, True)
        log_operation("import_users", "admin", f"file={file_path} added={added} skipped={len(errors)}")
        summary = f"Import finished: {added} user(s) added, {len(errors)} skipped."
        if errors:
            summary += "\n  " + "\n  ".join(errors[:5])
            if len(errors) > 5:
                summary += f"\n  ... and {len(errors) - 5} more."
        return True, summary


data_io_service = DataIOService()
