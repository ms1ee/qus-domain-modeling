"""Data import/export in JSON and CSV formats."""
import csv
import datetime
import json
import os
import re
import sqlite3

from config.settings import FILE_PATHS, ensure_directories
from services.auth_service import current_actor_id
from utils.database import db_manager, fetch_one
from utils.encrypt import encryptor
from utils.logger import log_error, log_operation
from utils.validators import clean_text, validator

USER_SQL = ("SELECT StudentId, Name, Password, IsAdmin, tel, CreateTime, UpdateTime "
            "FROM user ORDER BY StudentId")
USER_FIELDS = ["StudentId", "Name", "Password", "IsAdmin", "tel", "CreateTime", "UpdateTime"]
BOOK_SQL = ("SELECT BookName, BookId, Auth, Category, Publisher, PublishTime, NumStorage, "
            "NumCanBorrow, NumBookinged, CreateTime, UpdateTime FROM book ORDER BY BookId")
BOOK_FIELDS = ["BookName", "BookId", "Auth", "Category", "Publisher", "PublishTime",
               "NumStorage", "NumCanBorrow", "NumBookinged", "CreateTime", "UpdateTime"]
MD5_RE = re.compile(r"^[0-9a-fA-F]{32}$")


def _lower_keys(raw):
    return {str(key).strip().lower(): value for key, value in raw.items()}


def _pick(lowered, *keys):
    for key in keys:
        value = lowered.get(key)
        if value is not None and str(value).strip() != "":
            return str(value).strip()
    return ""


class DataIO:
    def __init__(self):
        self.last_error = ""

    # ----- helpers -----
    def _export_path(self, stem, extension, path=None):
        if path:
            return path
        ensure_directories()
        os.makedirs(FILE_PATHS["export_dir"], exist_ok=True)
        stamp = datetime.datetime.now().strftime("%Y%m%d_%H%M%S")
        return os.path.join(FILE_PATHS["export_dir"], f"{stem}_{stamp}.{extension}")

    def _fail(self, operation, exc):
        if isinstance(exc, FileNotFoundError):
            self.last_error = "File not found. Please check the path."
        elif isinstance(exc, PermissionError):
            self.last_error = "Permission denied. Please check the file permissions."
        elif isinstance(exc, ValueError):
            self.last_error = "The file content is not valid JSON or CSV data."
        elif isinstance(exc, sqlite3.Error):
            self.last_error = "A database error occurred during the operation."
        else:
            self.last_error = "The file operation failed."
        log_error(operation, str(exc))
        return None

    def _export_rows(self, operation, sql, fields, stem, fmt, path=None):
        try:
            rows = db_manager.execute_query(sql)
            target = self._export_path(stem, fmt, path)
            if fmt == "json":
                with open(target, "w", encoding="utf-8") as handle:
                    json.dump(rows, handle, ensure_ascii=False, indent=2)
            else:
                with open(target, "w", newline="", encoding="utf-8") as handle:
                    writer = csv.DictWriter(handle, fieldnames=fields, extrasaction="ignore")
                    writer.writeheader()
                    writer.writerows(rows)
            self.last_error = ""
            log_operation(operation, current_actor_id(), f"exported {len(rows)} records to {target}")
            return target
        except (OSError, sqlite3.Error, ValueError, TypeError) as exc:
            return self._fail(operation, exc)

    def _load_records(self, path, kind):
        extension = os.path.splitext(path)[1].lower()
        if extension == ".json":
            with open(path, "r", encoding="utf-8-sig") as handle:
                data = json.load(handle)
            if isinstance(data, dict):
                records = data.get(kind)
                if records is None:
                    records = next((value for value in data.values() if isinstance(value, list)), None)
                data = records
            if not isinstance(data, list):
                raise ValueError("JSON data must contain a list of records")
            return data
        if extension == ".csv":
            with open(path, "r", newline="", encoding="utf-8-sig") as handle:
                return list(csv.DictReader(handle))
        raise ValueError("Unsupported file format. Use .json or .csv")

    # ----- export -----
    def export_users_csv(self, path=None):
        return self._export_rows("export_users_csv", USER_SQL, USER_FIELDS, "users_export", "csv", path)

    def export_users_json(self, path=None):
        return self._export_rows("export_users_json", USER_SQL, USER_FIELDS, "users_export", "json", path)

    def export_books_json(self, path=None):
        return self._export_rows("export_books_json", BOOK_SQL, BOOK_FIELDS, "books_export", "json", path)

    def export_books_csv(self, path=None):
        return self._export_rows("export_books_csv", BOOK_SQL, BOOK_FIELDS, "books_export", "csv", path)

    # ----- import -----
    def _normalize_book(self, raw):
        low = _lower_keys(raw)
        return {
            "book_name": _pick(low, "bookname", "book_name", "title"),
            "book_id": _pick(low, "bookid", "book_id", "isbn", "id"),
            "auth": _pick(low, "auth", "author"),
            "category": _pick(low, "category"),
            "publisher": _pick(low, "publisher"),
            "publish_time": _pick(low, "publishtime", "publish_time", "publication_time"),
            "num_storage": _pick(low, "numstorage", "num_storage", "stock") or "0",
        }

    def _book_error(self, rec):
        checks = [
            validator.validate_book_title(rec["book_name"]),
            validator.validate_book_id(rec["book_id"]),
            validator.validate_author(rec["auth"]),
            validator.validate_category(rec["category"]),
            validator.validate_publisher(rec["publisher"]),
            validator.validate_optional_date(rec["publish_time"]),
            validator.validate_stock(rec["num_storage"]),
        ]
        for valid, error in checks:
            if not valid:
                return error
        return ""

    def _normalize_user(self, raw):
        low = _lower_keys(raw)
        admin_text = _pick(low, "isadmin", "is_admin", "role").lower()
        return {
            "student_id": _pick(low, "studentid", "student_id"),
            "name": _pick(low, "name"),
            "password": _pick(low, "password"),
            "is_admin": admin_text in ("1", "true", "yes", "y", "admin"),
            "tel": _pick(low, "tel", "contact"),
        }

    def _user_error(self, rec):
        if not validator.validate_student_id(rec["student_id"])[0]:
            return validator.validate_student_id(rec["student_id"])[1]
        if not validator.validate_name(rec["name"])[0]:
            return validator.validate_name(rec["name"])[1]
        if not MD5_RE.match(rec["password"]):
            valid, error = validator.validate_password(rec["password"])
            if not valid:
                return error
        valid, error = validator.validate_tel(rec["tel"])
        if not valid:
            return error
        return ""

    def import_books(self, path):
        """Import books from a JSON or CSV file. Returns the number imported, or None on failure."""
        try:
            records = self._load_records(path, "books")
            imported, skipped = 0, 0
            with db_manager.transaction() as conn:
                for raw in records:
                    if not isinstance(raw, dict):
                        skipped += 1
                        continue
                    rec = self._normalize_book(raw)
                    if self._book_error(rec):
                        skipped += 1
                        continue
                    if fetch_one(conn, "SELECT BookId FROM book WHERE BookId = ?", (rec["book_id"],)):
                        skipped += 1
                        continue
                    stock = int(rec["num_storage"])
                    conn.execute(
                        "INSERT INTO book (BookName, BookId, Auth, Category, Publisher, PublishTime, "
                        "NumStorage, NumCanBorrow, NumBookinged) VALUES (?, ?, ?, ?, ?, ?, ?, ?, 0)",
                        (rec["book_name"], rec["book_id"], rec["auth"], rec["category"] or None,
                         rec["publisher"] or None, rec["publish_time"] or None, stock, stock),
                    )
                    imported += 1
            self.last_error = f"{skipped} record(s) were skipped (invalid or duplicate)." if skipped else ""
            log_operation("import_books", current_actor_id(),
                          f"imported {imported}, skipped {skipped} from {path}")
            return imported
        except (OSError, ValueError, sqlite3.Error) as exc:
            return self._fail("import_books", exc)

    def import_users(self, path):
        """Import users from a JSON or CSV file. Returns the number imported, or None on failure."""
        try:
            records = self._load_records(path, "users")
            imported, skipped = 0, 0
            with db_manager.transaction() as conn:
                for raw in records:
                    if not isinstance(raw, dict):
                        skipped += 1
                        continue
                    rec = self._normalize_user(raw)
                    if self._user_error(rec):
                        skipped += 1
                        continue
                    if fetch_one(conn, "SELECT StudentId FROM user WHERE StudentId = ?", (rec["student_id"],)):
                        skipped += 1
                        continue
                    stored = rec["password"] if MD5_RE.match(rec["password"]) else encryptor.md5_hash(rec["password"])
                    conn.execute(
                        "INSERT INTO user (StudentId, Name, Password, IsAdmin, tel) VALUES (?, ?, ?, ?, ?)",
                        (rec["student_id"], rec["name"], stored, 1 if rec["is_admin"] else 0,
                         clean_text(rec["tel"]) or None),
                    )
                    imported += 1
            self.last_error = f"{skipped} record(s) were skipped (invalid or duplicate)." if skipped else ""
            log_operation("import_users", current_actor_id(),
                          f"imported {imported}, skipped {skipped} from {path}")
            return imported
        except (OSError, ValueError, sqlite3.Error) as exc:
            return self._fail("import_users", exc)


data_io = DataIO()
