"""Data import and export in JSON and CSV formats."""
import csv
import datetime
import json
import os
import re

from config.settings import FILE_PATHS
from services.auth_service import auth_service
from services.book_service import book_service
from utils.database import DatabaseError, db_manager
from utils.encrypt import encryptor
from utils.logger import log_error, log_operation
from utils.validators import validator

USER_EXPORT_FIELDS = ["StudentId", "Name", "Password", "IsAdmin", "tel", "CreateTime"]
BOOK_EXPORT_FIELDS = ["BookName", "BookId", "Auth", "Category", "Publisher", "PublishTime",
                      "NumStorage", "NumCanBorrow", "NumBookinged"]
_HASH_RE = re.compile(r"[0-9a-fA-F]{32}")


def _field(record, *names):
    """Case-insensitive lookup of the first matching key. Returns a stripped string ('' if missing)."""
    lowered = {str(k).strip().lower(): v for k, v in record.items() if k is not None}
    for name in names:
        value = lowered.get(name.lower())
        if value is not None:
            return str(value).strip()
    return ""


def _default_path(kind, extension):
    stamp = datetime.datetime.now().strftime("%Y%m%d_%H%M%S")
    return os.path.join(FILE_PATHS["export_dir"], f"{kind}_{stamp}.{extension}")


class DataIOService:
    # ---------- export ----------
    def _write_records(self, records, fields, file_format, target):
        os.makedirs(os.path.dirname(target), exist_ok=True)
        if file_format == "csv":
            with open(target, "w", newline="", encoding="utf-8") as handle:
                writer = csv.DictWriter(handle, fieldnames=fields, extrasaction="ignore")
                writer.writeheader()
                writer.writerows(records)
        else:
            with open(target, "w", encoding="utf-8") as handle:
                json.dump(records, handle, ensure_ascii=False, indent=2, default=str)

    def export_users(self, file_format="csv", path=None):
        """Export user data (default CSV). Returns the file path or None on failure."""
        if file_format not in ("csv", "json"):
            return None
        try:
            users = db_manager.execute_query(
                "SELECT StudentId, Name, Password, IsAdmin, tel, CreateTime FROM user ORDER BY StudentId")
        except DatabaseError:
            return None
        target = path or _default_path("users", file_format)
        try:
            self._write_records(users, USER_EXPORT_FIELDS, file_format, target)
        except (OSError, TypeError, ValueError) as exc:
            log_error("export_users", str(exc))
            return None
        log_operation("EXPORT", auth_service.actor(), f"users exported to {target}")
        return target

    def export_books(self, file_format="json", path=None):
        """Export book data (default JSON). Returns the file path or None on failure."""
        if file_format not in ("csv", "json"):
            return None
        books = [{f: row.get(f) for f in BOOK_EXPORT_FIELDS} for row in book_service.get_all_books()]
        target = path or _default_path("books", file_format)
        try:
            self._write_records(books, BOOK_EXPORT_FIELDS, file_format, target)
        except (OSError, TypeError, ValueError) as exc:
            log_error("export_books", str(exc))
            return None
        log_operation("EXPORT", auth_service.actor(), f"books exported to {target}")
        return target

    # ---------- import ----------
    @staticmethod
    def _read_records(path):
        """Return (records, error_message). records is None on failure."""
        if not path:
            return None, "No file path was given."
        extension = os.path.splitext(path)[1].lower()
        try:
            if extension == ".json":
                with open(path, "r", encoding="utf-8") as handle:
                    data = json.load(handle)
                if isinstance(data, dict):
                    data = next((v for v in data.values() if isinstance(v, list)), None)
                if not isinstance(data, list):
                    return None, "JSON file must contain a list of records."
                return [r for r in data if isinstance(r, dict)], ""
            if extension == ".csv":
                with open(path, "r", newline="", encoding="utf-8-sig") as handle:
                    return list(csv.DictReader(handle)), ""
            return None, "Unsupported file type. Use .json or .csv."
        except FileNotFoundError:
            return None, f"File not found: {path}"
        except PermissionError:
            return None, f"Permission denied when reading: {path}"
        except (OSError, json.JSONDecodeError, UnicodeDecodeError, csv.Error) as exc:
            log_error("read_records", f"{path}: {exc}")
            return None, f"Cannot read the file: {exc}"

    def import_books(self, path):
        """Import books from JSON or CSV. Returns (bool success, message)."""
        records, error = self._read_records(path)
        if records is None:
            return False, error
        imported, errors = 0, []
        for index, record in enumerate(records, start=1):
            ok, msg = book_service.add_book(
                _field(record, "BookName", "title", "book_name", "name"),
                _field(record, "BookId", "book_id", "id"),
                _field(record, "Auth", "author"),
                category=_field(record, "Category", "category") or None,
                publisher=_field(record, "Publisher", "publisher") or None,
                publish_time=_field(record, "PublishTime", "publish_time") or None,
                num_storage=_field(record, "NumStorage", "stock", "num_storage") or "0")
            if ok:
                imported += 1
            else:
                errors.append(f"record {index}: {msg}")
        log_operation("IMPORT_BOOKS", auth_service.actor(), f"{imported} imported from {path}")
        summary = f"Imported {imported} book(s); {len(errors)} record(s) failed."
        if errors:
            summary += " Examples: " + "; ".join(errors[:3])
        return imported > 0 or not records, summary

    def _import_user_record(self, record):
        sid = _field(record, "StudentId", "student_id", "id")
        name = _field(record, "Name", "name")
        password = _field(record, "Password", "password")
        contact = _field(record, "tel", "contact", "phone")
        admin_text = _field(record, "IsAdmin", "is_admin", "admin").lower() or "0"
        ok, msg = validator.validate_student_id(sid)
        if not ok:
            return False, msg
        ok, msg = validator.validate_name(name)
        if not ok:
            return False, msg
        if not password:
            return False, f"Student {sid}: password is missing."
        if _HASH_RE.fullmatch(password):
            password_hash = password.lower()
        else:
            ok, msg = validator.validate_password(password)
            if not ok:
                return False, msg
            password_hash = encryptor.md5_hash(password)
        if contact:
            ok, msg = validator.validate_contact(contact)
            if not ok:
                return False, msg
        if admin_text in ("1", "true", "yes", "y"):
            is_admin = 1
        elif admin_text in ("0", "false", "no", "n"):
            is_admin = 0
        else:
            return False, f"Student {sid}: IsAdmin must be 0 or 1."
        try:
            with db_manager.transaction() as conn:
                if conn.execute("SELECT 1 FROM user WHERE StudentId = ?", (sid,)).fetchone() is not None:
                    return False, f"Student ID '{sid}' already exists; skipped."
                conn.execute("INSERT INTO user (StudentId, Name, Password, IsAdmin, tel) VALUES (?, ?, ?, ?, ?)",
                             (sid, name, password_hash, is_admin, contact or None))
        except DatabaseError as exc:
            return False, str(exc)
        return True, ""

    def import_users(self, path):
        """Import users from JSON or CSV. Passwords may be plaintext or 32-char MD5 hashes."""
        records, error = self._read_records(path)
        if records is None:
            return False, error
        imported, errors = 0, []
        for index, record in enumerate(records, start=1):
            ok, msg = self._import_user_record(record)
            if ok:
                imported += 1
            else:
                errors.append(f"record {index}: {msg}")
        log_operation("IMPORT_USERS", auth_service.actor(), f"{imported} imported from {path}")
        summary = f"Imported {imported} user(s); {len(errors)} record(s) failed."
        if errors:
            summary += " Examples: " + "; ".join(errors[:3])
        return imported > 0 or not records, summary


data_io_service = DataIOService()
