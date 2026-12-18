"""Import and export of user and book data in JSON and CSV formats."""
import csv
import datetime
import json
import os
import re
import sqlite3

from config.settings import FILE_PATHS
from utils.database import db_manager
from utils.encrypt import encryptor
from utils.logger import log_error, log_operation
from utils.validators import validator

HASH_RE = re.compile(r"[0-9a-f]{32}")

USER_ALIASES = {
    "studentid": "StudentId", "sid": "StudentId",
    "name": "Name",
    "password": "Password", "pwd": "Password",
    "isadmin": "IsAdmin", "admin": "IsAdmin",
    "tel": "Tel", "phone": "Tel", "contact": "Tel",
}

BOOK_ALIASES = {
    "bookname": "BookName", "title": "BookName",
    "bookid": "BookId", "isbn": "BookId",
    "auth": "Auth", "author": "Auth",
    "category": "Category",
    "publisher": "Publisher",
    "publishtime": "PublishTime", "publishdate": "PublishTime",
    "numstorage": "NumStorage", "stock": "NumStorage", "quantity": "NumStorage",
}


def _normalize(record, aliases):
    result = {}
    for key, value in record.items():
        normalized = re.sub(r"[^a-z0-9]", "", str(key).lower())
        if normalized in aliases:
            result[aliases[normalized]] = value
    return result


def _text_or_none(value):
    if value is None:
        return None
    text = str(value).strip()
    return text if text else None


class DataIOService:

    @staticmethod
    def _default_path(name, ext):
        stamp = datetime.datetime.now().strftime("%Y%m%d_%H%M%S")
        return os.path.join(FILE_PATHS["export_dir"], f"{name}_{stamp}.{ext}")

    @staticmethod
    def _write(path, writer_fn):
        try:
            os.makedirs(os.path.dirname(os.path.abspath(path)), exist_ok=True)
            with open(path, "w", encoding="utf-8", newline="") as handle:
                writer_fn(handle)
            return True
        except PermissionError:
            print(f"Permission denied while writing {path}.")
        except OSError as exc:
            print(f"Could not write file {path}: {exc}")
        log_error("DATA_EXPORT", f"write failed: {path}")
        return False

    def export_users_csv(self, path=None):
        """Export user accounts (password hashes only) as CSV. Returns the file path or None."""
        path = path or self._default_path("users", "csv")
        rows = db_manager.execute_query(
            "SELECT StudentId, Name, Password, IsAdmin, tel, CreateTime, UpdateTime FROM user ORDER BY StudentId"
        )
        fields = ["StudentId", "Name", "Password", "IsAdmin", "tel", "CreateTime", "UpdateTime"]

        def writer(handle):
            csv_writer = csv.DictWriter(handle, fieldnames=fields)
            csv_writer.writeheader()
            csv_writer.writerows(rows)

        if not self._write(path, writer):
            return None
        log_operation("DATA_EXPORT", "admin", f"exported {len(rows)} users to {path}")
        return path

    def export_books_json(self, path=None):
        """Export book data as JSON. Returns the file path or None."""
        path = path or self._default_path("books", "json")
        rows = db_manager.execute_query(
            "SELECT BookName, BookId, Auth, Category, Publisher, PublishTime, NumStorage, "
            "NumCanBorrow, NumBookinged FROM book ORDER BY BookId"
        )

        def writer(handle):
            json.dump(rows, handle, ensure_ascii=False, indent=2)

        if not self._write(path, writer):
            return None
        log_operation("DATA_EXPORT", "admin", f"exported {len(rows)} books to {path}")
        return path

    def _read_records(self, path):
        """Read a JSON or CSV file into a list of dict records. Returns None on failure."""
        if not path:
            print("No file path given.")
            return None
        ext = os.path.splitext(path)[1].lower()
        if ext not in (".json", ".csv"):
            print("Unsupported file type. Please use a .json or .csv file.")
            return None
        try:
            if ext == ".json":
                with open(path, "r", encoding="utf-8") as handle:
                    data = json.load(handle)
                if isinstance(data, dict):
                    data = next((value for value in data.values() if isinstance(value, list)), None)
                if not isinstance(data, list):
                    raise ValueError("JSON must contain a list of records")
                return [item for item in data if isinstance(item, dict)]
            with open(path, "r", encoding="utf-8-sig", newline="") as handle:
                return [dict(row) for row in csv.DictReader(handle)]
        except FileNotFoundError:
            print(f"File not found: {path}")
        except PermissionError:
            print(f"Permission denied reading: {path}")
        except (ValueError, csv.Error) as exc:
            print(f"The file could not be parsed: {exc}")
        except OSError as exc:
            print(f"Could not read file: {exc}")
        log_error("DATA_IMPORT", f"read failed: {path}")
        return None

    def import_users(self, path):
        """Import users from JSON/CSV. Returns the number imported, or None on read failure."""
        records = self._read_records(path)
        if records is None:
            return None
        rows, skipped = [], 0
        for raw in records:
            rec = _normalize(raw, USER_ALIASES)
            ok_sid, _ = validator.validate_student_id(rec.get("StudentId"))
            ok_name, _ = validator.validate_name(rec.get("Name"))
            password = "" if rec.get("Password") is None else str(rec.get("Password"))
            if not (ok_sid and ok_name and password):
                skipped += 1
                continue
            if HASH_RE.fullmatch(password):
                hashed = password
            elif validator.validate_password(password)[0]:
                hashed = encryptor.md5_hash(password)
            else:
                skipped += 1
                continue
            tel = _text_or_none(rec.get("Tel"))
            if tel is not None and not validator.validate_tel(tel)[0]:
                tel = None
            is_admin = 1 if str(rec.get("IsAdmin", "0")).strip().lower() in ("1", "true", "yes", "y") else 0
            rows.append((str(rec["StudentId"]).strip(), str(rec["Name"]).strip(), hashed, is_admin, tel))
        imported = 0
        try:
            with db_manager.transaction() as conn:
                for row in rows:
                    cursor = conn.execute(
                        "INSERT OR IGNORE INTO user (StudentId, Name, Password, IsAdmin, tel) VALUES (?, ?, ?, ?, ?)",
                        row,
                    )
                    if cursor.rowcount == 1:
                        imported += 1
                    else:
                        skipped += 1
        except sqlite3.Error as exc:
            log_error("DATA_IMPORT", str(exc))
            print("Import failed because of a database error.")
            return None
        log_operation("DATA_IMPORT", "admin", f"imported {imported} users from {path}")
        print(f"Imported {imported} user(s); skipped {skipped} record(s).")
        return imported

    def import_books(self, path):
        """Import books from JSON/CSV. Returns the number imported, or None on read failure."""
        records = self._read_records(path)
        if records is None:
            return None
        rows, skipped = [], 0
        for raw in records:
            rec = _normalize(raw, BOOK_ALIASES)
            title_ok, _ = validator.validate_book_name(rec.get("BookName"))
            id_ok, _ = validator.validate_book_id(rec.get("BookId"))
            author_ok, _ = validator.validate_author(rec.get("Auth"))
            if not (title_ok and id_ok and author_ok):
                skipped += 1
                continue
            category = _text_or_none(rec.get("Category"))
            if category is not None and not validator.validate_category(category)[0]:
                category = None
            publisher = _text_or_none(rec.get("Publisher"))
            if publisher is not None and not validator.validate_publisher(publisher)[0]:
                publisher = None
            publish_time = _text_or_none(rec.get("PublishTime"))
            if publish_time is not None and not validator.validate_date(publish_time)[0]:
                publish_time = None
            ok, copies, _ = validator.parse_non_negative_int(rec.get("NumStorage") or 0)
            if not ok:
                skipped += 1
                continue
            rows.append((str(rec["BookName"]).strip(), str(rec["BookId"]).strip(), str(rec["Auth"]).strip(),
                         category, publisher, publish_time, copies, copies))
        imported = 0
        try:
            with db_manager.transaction() as conn:
                for row in rows:
                    cursor = conn.execute(
                        "INSERT OR IGNORE INTO book (BookName, BookId, Auth, Category, Publisher, PublishTime, "
                        "NumStorage, NumCanBorrow, NumBookinged) VALUES (?, ?, ?, ?, ?, ?, ?, ?, 0)",
                        row,
                    )
                    if cursor.rowcount == 1:
                        imported += 1
                    else:
                        skipped += 1
        except sqlite3.Error as exc:
            log_error("DATA_IMPORT", str(exc))
            print("Import failed because of a database error.")
            return None
        log_operation("DATA_IMPORT", "admin", f"imported {imported} books from {path}")
        print(f"Imported {imported} book(s); skipped {skipped} record(s).")
        return imported


data_io_service = DataIOService()
