"""Batch import and export of users and books (JSON and CSV)."""

import csv
import json
import os
import sqlite3
import time

from config.settings import FILE_PATHS
from services.book_service import book_service
from services.user_service import user_service
from utils.database import DB_ERROR_MESSAGE
from utils.logger import log_error, log_operation

USER_EXPORT_FIELDS = ["StudentId", "Name", "IsAdmin", "tel", "CreateTime", "UpdateTime"]
BOOK_EXPORT_FIELDS = ["BookName", "BookId", "Auth", "Category", "Publisher", "PublishTime",
                      "NumStorage", "NumCanBorrow", "NumBookinged"]


def _file_error(exc):
    if isinstance(exc, FileNotFoundError):
        return f"File not found: {exc.filename or exc}"
    if isinstance(exc, PermissionError):
        return "Permission denied while accessing the file."
    if isinstance(exc, (json.JSONDecodeError, UnicodeDecodeError)):
        return "The file is not valid JSON / UTF-8 text."
    if isinstance(exc, csv.Error):
        return "The CSV file is malformed."
    if isinstance(exc, OSError):
        return f"File operation failed: {exc.strerror or exc}"
    if isinstance(exc, sqlite3.Error):
        return DB_ERROR_MESSAGE
    return "The operation could not be completed."


def _default_path(kind, ext):
    stamp = time.strftime("%Y%m%d_%H%M%S")
    return os.path.join(FILE_PATHS["export_dir"], f"{kind}_export_{stamp}.{ext}")


def _load_records(file_path):
    ext = os.path.splitext(file_path)[1].lower()
    if ext == ".json":
        with open(file_path, encoding="utf-8") as fh:
            data = json.load(fh)
        if isinstance(data, dict):
            for key in ("books", "users", "data", "records"):
                if key in data:
                    data = data[key]
                    break
        if not isinstance(data, list):
            raise ValueError("The JSON file must contain a list of records.")
        return data
    if ext == ".csv":
        with open(file_path, newline="", encoding="utf-8-sig") as fh:
            return list(csv.DictReader(fh))
    raise ValueError("Unsupported file format. Use a .json or .csv file.")


def _pick(record, *keys):
    for key in keys:
        if key in record and record[key] is not None:
            value = str(record[key]).strip()
            return value or None
    return None


class DataService:
    def export_users_csv(self, file_path=None):
        """Export user data (without password hashes) as CSV. Returns (success, message)."""
        try:
            path = file_path or _default_path("users", "csv")
            os.makedirs(os.path.dirname(os.path.abspath(path)), exist_ok=True)
            rows = user_service.get_all_users()
            with open(path, "w", newline="", encoding="utf-8") as fh:
                writer = csv.DictWriter(fh, fieldnames=USER_EXPORT_FIELDS, extrasaction="ignore")
                writer.writeheader()
                writer.writerows(rows)
            log_operation("EXPORT", None, f"{len(rows)} users -> {path}")
            return True, f"Exported {len(rows)} user(s) to {path}."
        except (OSError, ValueError, csv.Error, sqlite3.Error) as exc:
            log_error("EXPORT_USERS", str(exc))
            return False, _file_error(exc)

    def export_books_json(self, file_path=None):
        """Export book data as JSON. Returns (success, message)."""
        try:
            path = file_path or _default_path("books", "json")
            os.makedirs(os.path.dirname(os.path.abspath(path)), exist_ok=True)
            rows = book_service.get_all_books()
            data = [{k: row[k] for k in BOOK_EXPORT_FIELDS} for row in rows]
            with open(path, "w", encoding="utf-8") as fh:
                json.dump(data, fh, ensure_ascii=False, indent=2)
            log_operation("EXPORT", None, f"{len(data)} books -> {path}")
            return True, f"Exported {len(data)} book(s) to {path}."
        except (OSError, ValueError, sqlite3.Error) as exc:
            log_error("EXPORT_BOOKS", str(exc))
            return False, _file_error(exc)

    def import_books(self, file_path):
        """Import books from a JSON or CSV file. Returns (success, summary)."""
        try:
            records = _load_records(file_path)
        except (OSError, ValueError, csv.Error) as exc:
            log_error("IMPORT_BOOKS", str(exc))
            return False, _file_error(exc)

        added, failures = 0, []
        for index, rec in enumerate(records, start=1):
            if not isinstance(rec, dict):
                failures.append(f"record {index}: not an object")
                continue
            ok, msg = book_service.add_book(
                book_name=_pick(rec, "BookName", "book_name", "title"),
                book_id=_pick(rec, "BookId", "book_id", "isbn"),
                auth=_pick(rec, "Auth", "auth", "author"),
                category=_pick(rec, "Category", "category"),
                publisher=_pick(rec, "Publisher", "publisher"),
                publish_time=_pick(rec, "PublishTime", "publish_time"),
                num_storage=_pick(rec, "NumStorage", "num_storage", "stock") or 0,
            )
            if ok:
                added += 1
            else:
                failures.append(f"record {index}: {msg}")
        log_operation("IMPORT", None, f"books added={added} failed={len(failures)}")
        return True, self._summary("book", added, failures)

    def import_users(self, file_path):
        """Import users from a JSON or CSV file (plaintext Password is hashed). Returns (success, summary)."""
        try:
            records = _load_records(file_path)
        except (OSError, ValueError, csv.Error) as exc:
            log_error("IMPORT_USERS", str(exc))
            return False, _file_error(exc)

        added, failures = 0, []
        for index, rec in enumerate(records, start=1):
            if not isinstance(rec, dict):
                failures.append(f"record {index}: not an object")
                continue
            student_id = _pick(rec, "StudentId", "student_id")
            ok, msg = user_service.register_user(
                student_id or "",
                _pick(rec, "Name", "name") or "",
                _pick(rec, "Password", "password") or "",
                _pick(rec, "tel", "Tel", "contact"),
            )
            if not ok:
                failures.append(f"record {index}: {msg}")
                continue
            added += 1
            flag = (_pick(rec, "IsAdmin", "is_admin") or "").lower()
            if flag in ("1", "true", "yes"):
                user_service.set_admin(student_id, True)
        log_operation("IMPORT", None, f"users added={added} failed={len(failures)}")
        return True, self._summary("user", added, failures)

    @staticmethod
    def _summary(kind, added, failures):
        text = f"Import finished: {added} {kind}(s) added, {len(failures)} failed."
        for line in failures[:5]:
            text += f"\n  - {line}"
        if len(failures) > 5:
            text += f"\n  ... and {len(failures) - 5} more."
        return text


data_service = DataService()
