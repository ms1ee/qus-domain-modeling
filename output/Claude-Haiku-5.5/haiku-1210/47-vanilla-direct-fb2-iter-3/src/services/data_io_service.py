"""Import and export of user and book data in JSON and CSV formats."""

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
BOOK_EXPORT_FIELDS = ["BookName", "BookId", "Auth", "Category", "Publisher", "PublishTime",
                      "NumStorage", "NumCanBorrow", "NumBookinged", "CreateTime", "UpdateTime"]


def _actor():
    user = auth_service.current_user
    return user["StudentId"] if user else "system"


def _default_path(prefix, extension):
    stamp = datetime.now().strftime("%Y%m%d_%H%M%S")
    return os.path.join(FILE_PATHS["export_dir"], f"{prefix}_{stamp}.{extension}")


def _prepare_path(path):
    os.makedirs(os.path.dirname(os.path.abspath(path)), exist_ok=True)


def _describe_os_error(exc):
    if isinstance(exc, PermissionError):
        return "permission denied."
    if isinstance(exc, FileNotFoundError):
        return "file or directory not found."
    return "file system error."


def _normalise(record):
    result = {}
    for key, value in record.items():
        if key is None:
            continue
        clean_key = str(key).strip().lower()
        result[clean_key] = value.strip() if isinstance(value, str) else value
    return result


def _pick(record, *names):
    for name in names:
        value = record.get(name)
        if value is not None and str(value).strip() != "":
            return str(value).strip()
    return None


def _summary(kind, added, failed):
    message = f"Imported {added} {kind}(s); {len(failed)} record(s) skipped."
    if failed:
        message += " First issues: " + "; ".join(failed[:5])
    return message


class DataIOService:
    def export_users_csv(self, file_path=None):
        path = file_path or _default_path("users_export", "csv")
        try:
            users = user_service.get_all_users()
            _prepare_path(path)
            with open(path, "w", newline="", encoding="utf-8-sig") as handle:
                writer = csv.DictWriter(handle, fieldnames=USER_EXPORT_FIELDS, extrasaction="ignore")
                writer.writeheader()
                for user in users:
                    writer.writerow(user)
            log_operation("export_users", _actor(), f"exported {len(users)} users to {path}")
            return True, f"Exported {len(users)} user(s) to {path}."
        except OSError as exc:
            log_error("export_users", str(exc))
            return False, f"Export failed: {_describe_os_error(exc)}"

    def export_books_json(self, file_path=None):
        path = file_path or _default_path("books_export", "json")
        try:
            books = book_service.get_all_books()
            _prepare_path(path)
            with open(path, "w", encoding="utf-8") as handle:
                json.dump(books, handle, ensure_ascii=False, indent=2, default=str)
            log_operation("export_books", _actor(), f"exported {len(books)} books to {path}")
            return True, f"Exported {len(books)} book(s) to {path}."
        except OSError as exc:
            log_error("export_books", str(exc))
            return False, f"Export failed: {_describe_os_error(exc)}"

    def _read_records(self, path, extension):
        if extension == ".json":
            with open(path, "r", encoding="utf-8") as handle:
                data = json.load(handle)
            if isinstance(data, dict):
                for key in ("users", "books", "records", "data"):
                    if isinstance(data.get(key), list):
                        data = data[key]
                        break
                else:
                    raise ValueError("JSON object does not contain a list of records.")
            if not isinstance(data, list):
                raise ValueError("JSON must contain a list of records.")
            raw_records = data
        elif extension == ".csv":
            with open(path, "r", encoding="utf-8-sig", newline="") as handle:
                raw_records = list(csv.DictReader(handle))
        else:
            raise ValueError("Unsupported file type. Use .json or .csv.")
        return [_normalise(record) for record in raw_records if isinstance(record, dict)]

    def import_data_file(self, file_path):
        """Import users or books from a JSON or CSV file (detected from the fields)."""
        if not file_path or not os.path.isfile(file_path):
            return False, "File not found. Please check the path."
        extension = os.path.splitext(file_path)[1].lower()
        try:
            records = self._read_records(file_path, extension)
        except OSError as exc:
            log_error("import_data_file", str(exc))
            return False, f"Cannot read file: {_describe_os_error(exc)}"
        except (ValueError, csv.Error) as exc:
            log_error("import_data_file", str(exc))
            return False, f"Invalid file content: {exc}"
        if not records:
            return False, "No records were found in the file."
        keys = set().union(*records)
        if "studentid" in keys:
            return self._import_users(records)
        if "bookid" in keys:
            return self._import_books(records)
        return False, "Unrecognised data: expected StudentId (users) or BookId (books) fields."

    def _import_books(self, records):
        added = 0
        failed = []
        for index, record in enumerate(records, start=1):
            stock_raw = _pick(record, "numstorage", "stock", "quantity") or "0"
            try:
                stock = int(stock_raw)
            except ValueError:
                failed.append(f"row {index}: invalid stock quantity '{stock_raw}'")
                continue
            ok, message = book_service.add_book(
                _pick(record, "bookname", "title"),
                _pick(record, "bookid"),
                _pick(record, "auth", "author"),
                _pick(record, "category"),
                _pick(record, "publisher"),
                _pick(record, "publishtime", "publish_time"),
                stock,
            )
            if ok:
                added += 1
            else:
                failed.append(f"row {index}: {message}")
        log_operation("import_books", _actor(), f"imported {added} books, skipped {len(failed)}")
        return True, _summary("book", added, failed)

    def _import_users(self, records):
        added = 0
        failed = []
        for index, record in enumerate(records, start=1):
            admin_raw = (_pick(record, "isadmin", "admin") or "0").lower()
            is_admin = 1 if admin_raw in ("1", "y", "yes", "true") else 0
            ok, message = user_service.create_user(
                _pick(record, "studentid"),
                _pick(record, "name"),
                _pick(record, "password") or "",
                _pick(record, "tel", "contact"),
                is_admin=is_admin,
            )
            if ok:
                added += 1
            else:
                failed.append(f"row {index}: {message}")
        log_operation("import_users", _actor(), f"imported {added} users, skipped {len(failed)}")
        return True, _summary("user", added, failed)


data_io_service = DataIOService()
