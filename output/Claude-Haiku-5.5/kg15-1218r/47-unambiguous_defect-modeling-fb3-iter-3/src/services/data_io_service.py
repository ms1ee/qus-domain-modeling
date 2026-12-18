"""Import and export of user and book data in JSON and CSV formats."""

import csv
import datetime
import json
import os

from config.settings import FILE_PATHS
from services.auth_service import auth_service
from services.book_service import book_service
from services.user_service import user_service
from utils.database import DatabaseError
from utils.logger import log_error, log_operation


def _default_export_path(name: str, extension: str) -> str:
    stamp = datetime.datetime.now().strftime("%Y%m%d_%H%M%S")
    return os.path.join(FILE_PATHS["export_dir"], f"{name}_{stamp}.{extension}")


def _normalize(record: dict) -> dict:
    result = {}
    for key, value in record.items():
        if key is None:
            continue
        norm_key = str(key).strip().lower().replace("_", "").replace(" ", "")
        result[norm_key] = value.strip() if isinstance(value, str) else value
    return result


def _pick(record: dict, *names):
    for name in names:
        value = record.get(name)
        if value is not None and str(value).strip() != "":
            return value
    return None


def _is_truthy(value) -> bool:
    return str(value).strip().lower() in ("1", "true", "yes", "y", "admin")


def _file_error_text(exc: Exception) -> str:
    if isinstance(exc, FileNotFoundError):
        return "file not found."
    if isinstance(exc, PermissionError):
        return "permission denied."
    if isinstance(exc, ValueError):
        return str(exc)
    return "the file could not be read."


class DataIOService:
    def export_users_csv(self, path=None):
        """Export user data (password hashes are excluded) as CSV. Returns the path or None."""
        target = path or _default_export_path("users_export", "csv")
        try:
            users = user_service.get_all_users()
            os.makedirs(os.path.dirname(os.path.abspath(target)), exist_ok=True)
            with open(target, "w", newline="", encoding="utf-8") as handle:
                writer = csv.writer(handle)
                writer.writerow(["StudentId", "Name", "IsAdmin", "Tel", "CreateTime"])
                for user in users:
                    writer.writerow([user.studentId, user.name, user.isAdmin,
                                     user.tel or "", user.createTime or ""])
            log_operation("EXPORT_USERS", auth_service.operator_id(), f"file={target} rows={len(users)}")
            return target
        except (OSError, DatabaseError) as exc:
            log_error("EXPORT_USERS", str(exc))
            return None

    def export_books_json(self, path=None):
        """Export book data as JSON. Returns the path or None."""
        target = path or _default_export_path("books_export", "json")
        try:
            books = book_service.get_all_books()
            records = [
                {
                    "bookName": b.bookName,
                    "bookId": b.bookId,
                    "author": b.author,
                    "category": b.category,
                    "publisher": b.publisher,
                    "publishTime": b.publishTime,
                    "numStorage": b.numStorage,
                    "numCanBorrow": b.numCanBorrow,
                    "numBooked": b.numBooked,
                }
                for b in books
            ]
            os.makedirs(os.path.dirname(os.path.abspath(target)), exist_ok=True)
            with open(target, "w", encoding="utf-8") as handle:
                json.dump(records, handle, ensure_ascii=False, indent=2)
            log_operation("EXPORT_BOOKS", auth_service.operator_id(), f"file={target} rows={len(records)}")
            return target
        except (OSError, DatabaseError) as exc:
            log_error("EXPORT_BOOKS", str(exc))
            return None

    def _load_records(self, path: str) -> list:
        extension = os.path.splitext(path)[1].lower()
        with open(path, "r", encoding="utf-8-sig", newline="") as handle:
            if extension == ".json":
                data = json.load(handle)
                if isinstance(data, dict):
                    lists = [value for value in data.values() if isinstance(value, list)]
                    if not lists:
                        raise ValueError("JSON object does not contain a list of records.")
                    data = lists[0]
                if not isinstance(data, list):
                    raise ValueError("JSON content must be a list of records.")
                return [_normalize(item) for item in data if isinstance(item, dict)]
            if extension == ".csv":
                reader = csv.DictReader(handle)
                return [_normalize(row) for row in reader]
        raise ValueError("Unsupported file type. Use a .json or .csv file.")

    def import_books(self, path) -> tuple:
        try:
            records = self._load_records(path)
        except (OSError, ValueError) as exc:
            log_error("IMPORT_BOOKS", str(exc))
            return False, f"Import failed: {_file_error_text(exc)}"
        if not records:
            return False, "No records were found in the file."
        imported, errors = 0, []
        for index, record in enumerate(records, 1):
            ok, msg = book_service.add_book(
                _pick(record, "bookname", "title", "name"),
                _pick(record, "bookid", "isbn", "id"),
                _pick(record, "author", "auth"),
                _pick(record, "category"),
                _pick(record, "publisher"),
                _pick(record, "publishtime", "publishdate", "pubdate"),
                _pick(record, "numstorage", "stock", "quantity") or 0,
            )
            if ok:
                imported += 1
            elif len(errors) < 5:
                errors.append(f"record {index}: {msg}")
        summary = f"Imported {imported} of {len(records)} book record(s)."
        if errors:
            summary += " Skipped: " + "; ".join(errors)
        return imported > 0, summary

    def import_users(self, path) -> tuple:
        try:
            records = self._load_records(path)
        except (OSError, ValueError) as exc:
            log_error("IMPORT_USERS", str(exc))
            return False, f"Import failed: {_file_error_text(exc)}"
        if not records:
            return False, "No records were found in the file."
        imported, errors = 0, []
        for index, record in enumerate(records, 1):
            sid = _pick(record, "studentid", "studentnumber", "id")
            ok, msg = user_service.register_user(
                sid,
                _pick(record, "name"),
                _pick(record, "password"),
                _pick(record, "tel", "contact"),
            )
            if ok:
                imported += 1
                if _is_truthy(_pick(record, "isadmin", "admin") or "0"):
                    user_service.set_privilege(str(sid).strip(), True)
            elif len(errors) < 5:
                errors.append(f"record {index}: {msg}")
        summary = f"Imported {imported} of {len(records)} user record(s)."
        if errors:
            summary += " Skipped: " + "; ".join(errors)
        return imported > 0, summary


data_io_service = DataIOService()
