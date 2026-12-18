"""Import and export of user and book data (JSON and CSV)."""
import csv
import json
import os
import sqlite3
from datetime import datetime

from config.settings import FILE_PATHS
from services.auth_service import auth_service
from services.book_service import book_service
from services.user_service import user_service
from utils.database import db_manager
from utils.logger import log_error, log_operation

BOOK_KEY_MAP = {
    "bookname": "book_name", "title": "book_name",
    "bookid": "book_id", "id": "book_id",
    "auth": "auth", "author": "auth",
    "category": "category",
    "publisher": "publisher",
    "publishtime": "publish_time",
    "numstorage": "num_storage", "stock": "num_storage", "quantity": "num_storage",
}
USER_KEY_MAP = {
    "studentid": "student_id", "name": "name", "password": "password",
    "tel": "tel", "contact": "tel", "isadmin": "is_admin",
}


def _text(value):
    return "" if value is None else str(value).strip()


class DataIOService:
    @staticmethod
    def _export_path(prefix, ext):
        export_dir = FILE_PATHS["export_dir"]
        os.makedirs(export_dir, exist_ok=True)
        return os.path.join(export_dir, f"{prefix}_{datetime.now():%Y%m%d_%H%M%S}.{ext}")

    def export_users_csv(self, path=None):
        """Export user data (without password hashes) as CSV. Returns the path or None."""
        try:
            rows = db_manager.execute_query(
                "SELECT StudentId, Name, IsAdmin, tel, CreateTime FROM user ORDER BY StudentId")
            path = path or self._export_path("users_export", "csv")
            with open(path, "w", newline="", encoding="utf-8-sig") as handle:
                writer = csv.DictWriter(handle, fieldnames=["StudentId", "Name", "IsAdmin", "tel", "CreateTime"])
                writer.writeheader()
                writer.writerows(rows)
        except (OSError, sqlite3.Error) as exc:
            log_error("export_users_csv", str(exc))
            return None
        log_operation("EXPORT_USERS", auth_service.current_student_id(), f"file={path}")
        return path

    def export_books_json(self, path=None):
        """Export book data as JSON. Returns the path or None."""
        try:
            rows = db_manager.execute_query(
                "SELECT BookName, BookId, Auth, Category, Publisher, PublishTime, "
                "NumStorage, NumCanBorrow, NumBookinged FROM book ORDER BY BookId")
            path = path or self._export_path("books_export", "json")
            with open(path, "w", encoding="utf-8") as handle:
                json.dump(rows, handle, ensure_ascii=False, indent=2)
        except (OSError, sqlite3.Error, TypeError, ValueError) as exc:
            log_error("export_books_json", str(exc))
            return None
        log_operation("EXPORT_BOOKS", auth_service.current_student_id(), f"file={path}")
        return path

    @staticmethod
    def _load_records(path):
        """Read JSON or CSV into a list of dicts with normalised lower-case keys."""
        ext = os.path.splitext(path)[1].lower()
        if ext == ".json":
            with open(path, encoding="utf-8") as handle:
                data = json.load(handle)
            if isinstance(data, dict):
                for key in ("books", "users", "data", "records"):
                    if key in data:
                        data = data[key]
                        break
            if not isinstance(data, list):
                raise ValueError("JSON file must contain a list of records.")
            return [{str(k).strip().lower().replace("_", ""): v for k, v in item.items()}
                    for item in data if isinstance(item, dict)]
        if ext == ".csv":
            with open(path, newline="", encoding="utf-8-sig") as handle:
                reader = csv.DictReader(handle)
                return [{(k or "").strip().lower().replace("_", ""): _text(v)
                         for k, v in row.items()} for row in reader]
        raise ValueError("Unsupported file format. Use a .json or .csv file.")

    def import_books(self, path):
        """Import books from JSON/CSV. Returns (bool, message)."""
        try:
            records = self._load_records(path)
        except (OSError, ValueError) as exc:
            log_error("import_books", str(exc))
            return False, f"Import failed: {exc}"
        added, problems = 0, []
        for index, rec in enumerate(records, start=1):
            mapped = {BOOK_KEY_MAP[k]: v for k, v in rec.items() if k in BOOK_KEY_MAP}
            ok, msg = book_service.add_book(
                book_name=_text(mapped.get("book_name")),
                book_id=_text(mapped.get("book_id")),
                auth=_text(mapped.get("auth")),
                category=_text(mapped.get("category")) or None,
                publisher=_text(mapped.get("publisher")) or None,
                publish_time=_text(mapped.get("publish_time")) or None,
                num_storage=_text(mapped.get("num_storage")) or 0,
            )
            if ok:
                added += 1
            else:
                problems.append(f"record {index}: {msg}")
        summary = f"Imported {added} book(s); {len(problems)} record(s) skipped."
        if problems:
            summary += " First problems: " + "; ".join(problems[:3])
        log_operation("IMPORT_BOOKS", auth_service.current_student_id(), f"file={path} added={added}")
        return True, summary

    def import_users(self, path):
        """Import users from JSON/CSV (plain-text passwords are hashed). Returns (bool, message)."""
        try:
            records = self._load_records(path)
        except (OSError, ValueError) as exc:
            log_error("import_users", str(exc))
            return False, f"Import failed: {exc}"
        added, problems = 0, []
        for index, rec in enumerate(records, start=1):
            mapped = {USER_KEY_MAP[k]: v for k, v in rec.items() if k in USER_KEY_MAP}
            flag = _text(mapped.get("is_admin")).lower() in ("1", "true", "yes", "y")
            ok, msg = user_service.create_user(
                student_id=_text(mapped.get("student_id")),
                name=_text(mapped.get("name")),
                password=_text(mapped.get("password")) if mapped.get("password") is not None else "",
                tel=_text(mapped.get("tel")) or None,
                is_admin=1 if flag else 0,
            )
            if ok:
                added += 1
            else:
                problems.append(f"record {index}: {msg}")
        summary = f"Imported {added} user(s); {len(problems)} record(s) skipped."
        if problems:
            summary += " First problems: " + "; ".join(problems[:3])
        log_operation("IMPORT_USERS", auth_service.current_student_id(), f"file={path} added={added}")
        return True, summary


data_io_service = DataIOService()
