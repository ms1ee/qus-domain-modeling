"""Import/export of user and book data (CSV and JSON)."""
import csv
import json
import os
import re
from datetime import datetime

from config.settings import FILE_PATHS
from services.auth_service import current_actor
from services.book_service import book_service
from services.user_service import user_service
from utils.database import db_manager
from utils.encrypt import encryptor
from utils.logger import log_error, log_operation
from utils.validators import clean_text, validator

_USER_KEYS = {"studentid": "StudentId", "name": "Name", "password": "Password",
              "isadmin": "IsAdmin", "tel": "tel", "contact": "tel"}
_BOOK_KEYS = {"bookname": "BookName", "title": "BookName", "bookid": "BookId",
              "auth": "Auth", "author": "Auth", "category": "Category",
              "publisher": "Publisher", "publishtime": "PublishTime",
              "numstorage": "NumStorage", "stock": "NumStorage"}
_HEX32 = re.compile(r"[0-9a-fA-F]{32}")
USER_EXPORT_FIELDS = ["StudentId", "Name", "Password", "IsAdmin", "tel", "CreateTime", "UpdateTime"]


def _normalize_record(raw):
    out = {}
    for key, value in raw.items():
        if key is None:
            continue
        norm = re.sub(r"[\s_\-]", "", str(key)).lower()
        if norm in _USER_KEYS:
            out[_USER_KEYS[norm]] = value
        elif norm in _BOOK_KEYS:
            out[_BOOK_KEYS[norm]] = value
    return out


class ImportExportService:
    def _default_path(self, kind, ext):
        stamp = datetime.now().strftime("%Y%m%d_%H%M%S")
        return os.path.join(FILE_PATHS["export_dir"], f"{kind}_{stamp}.{ext}")

    def export_users_csv(self, path=None):
        """Export user accounts to CSV. Returns the file path or None."""
        rows = db_manager.execute_query(
            "SELECT StudentId, Name, Password, IsAdmin, tel, CreateTime, UpdateTime "
            "FROM user ORDER BY StudentId")
        target = path or self._default_path("users", "csv")
        try:
            os.makedirs(os.path.dirname(os.path.abspath(target)), exist_ok=True)
            with open(target, "w", newline="", encoding="utf-8") as handle:
                writer = csv.DictWriter(handle, fieldnames=USER_EXPORT_FIELDS)
                writer.writeheader()
                writer.writerows(rows)
        except OSError as exc:
            log_error("EXPORT_USERS", str(exc))
            print(f"Export failed: {exc}")
            return None
        log_operation("EXPORT_USERS", current_actor(), f"{len(rows)} rows -> {target}")
        return target

    def export_books_json(self, path=None):
        """Export book records to JSON. Returns the file path or None."""
        rows = db_manager.execute_query("SELECT * FROM book ORDER BY BookId")
        target = path or self._default_path("books", "json")
        try:
            os.makedirs(os.path.dirname(os.path.abspath(target)), exist_ok=True)
            with open(target, "w", encoding="utf-8") as handle:
                json.dump(rows, handle, indent=2, ensure_ascii=False, default=str)
        except OSError as exc:
            log_error("EXPORT_BOOKS", str(exc))
            print(f"Export failed: {exc}")
            return None
        log_operation("EXPORT_BOOKS", current_actor(), f"{len(rows)} rows -> {target}")
        return target

    @staticmethod
    def _read_json(path):
        with open(path, "r", encoding="utf-8") as handle:
            data = json.load(handle)
        if isinstance(data, list):
            return data
        if isinstance(data, dict):
            if "users" in data or "books" in data:
                return list(data.get("users", []) or []) + list(data.get("books", []) or [])
            return [data]
        raise ValueError("JSON root must be a list or an object")

    @staticmethod
    def _read_csv(path):
        with open(path, "r", newline="", encoding="utf-8-sig") as handle:
            return list(csv.DictReader(handle))

    def _import_book(self, rec):
        bid = clean_text(rec.get("BookId"))
        if bid and book_service.get_book_by_id(bid):
            return "skipped", f"{bid}: already exists"
        stock_raw = clean_text(rec.get("NumStorage")) or "0"
        stock = validator.to_non_negative_int(stock_raw)
        if stock is None:
            return "failed", f"{bid or '?'}: invalid stock quantity"
        ok, msg = book_service.add_book(
            rec.get("BookName", ""), bid, rec.get("Auth", ""),
            category=clean_text(rec.get("Category")) or None,
            publisher=clean_text(rec.get("Publisher")) or None,
            publish_time=clean_text(rec.get("PublishTime")) or None,
            num_storage=stock)
        return ("added" if ok else "failed"), (msg if not ok else bid)

    def _import_user(self, rec):
        sid = clean_text(rec.get("StudentId"))
        if sid and user_service.get_user_by_id(sid):
            return "skipped", f"{sid}: already exists"
        name = clean_text(rec.get("Name"))
        tel = clean_text(rec.get("tel")) or None
        for ok, msg in (validator.validate_student_id(sid), validator.validate_name(name),
                        validator.validate_tel(tel or "")):
            if not ok:
                return "failed", f"{sid or '?'}: {msg}"
        raw_pwd = "" if rec.get("Password") is None else str(rec.get("Password"))
        if not raw_pwd:
            return "failed", f"{sid}: missing password"
        if _HEX32.fullmatch(raw_pwd):
            pwd_hash = raw_pwd.lower()
        else:
            ok, msg = validator.validate_password(raw_pwd)
            if not ok:
                return "failed", f"{sid}: {msg}"
            pwd_hash = encryptor.md5_hash(raw_pwd)
        is_admin = 1 if str(rec.get("IsAdmin", "0")).strip().lower() in ("1", "true", "yes", "y") else 0
        try:
            with db_manager.transaction() as conn:
                conn.execute(
                    "INSERT INTO user (StudentId, Name, Password, IsAdmin, tel) VALUES (?, ?, ?, ?, ?)",
                    (sid, name, pwd_hash, is_admin, tel))
        except Exception as exc:  # sqlite errors reported as row failures
            log_error("IMPORT_USER", str(exc))
            return "failed", f"{sid}: database error"
        return "added", sid

    def import_file(self, path):
        """Import users and/or books from a JSON or CSV file.

        Returns (success, summary_message).
        """
        path = clean_text(path)
        if not path:
            return False, "No file path provided."
        ext = os.path.splitext(path)[1].lower()
        try:
            if ext == ".json":
                records = self._read_json(path)
            elif ext == ".csv":
                records = self._read_csv(path)
            else:
                return False, "Unsupported file type. Use a .json or .csv file."
        except FileNotFoundError:
            return False, f"File not found: {path}"
        except PermissionError:
            return False, f"Permission denied reading: {path}"
        except (json.JSONDecodeError, UnicodeDecodeError, csv.Error, ValueError) as exc:
            log_error("IMPORT_PARSE", str(exc))
            return False, f"Could not parse file: {exc}"
        except OSError as exc:
            log_error("IMPORT_FILE", str(exc))
            return False, f"File error: {exc}"

        counts = {"added": 0, "skipped": 0, "failed": 0}
        errors = []
        for raw in records:
            rec = _normalize_record(raw) if isinstance(raw, dict) else {}
            if "BookId" in rec:
                status, detail = self._import_book(rec)
            elif "StudentId" in rec:
                status, detail = self._import_user(rec)
            else:
                status, detail = "failed", "unrecognised record"
            counts[status] += 1
            if status == "failed" and len(errors) < 5:
                errors.append(detail)
        log_operation("IMPORT", current_actor(), f"{path}: {counts}")
        summary = (f"Import complete: {counts['added']} added, {counts['skipped']} skipped "
                   f"(duplicates), {counts['failed']} failed.")
        if errors:
            summary += "\nFirst errors:\n  - " + "\n  - ".join(errors)
        return True, summary


import_export_service = ImportExportService()
