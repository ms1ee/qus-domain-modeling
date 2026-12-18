"""Import and export of user and book data (JSON and CSV)."""
import csv
import json
import os
import re
from datetime import datetime

from config.settings import FILE_PATHS
from services.book_service import book_service
from services.user_service import user_service
from utils.database import DatabaseError
from utils.logger import log_error, log_operation

KEY_MAP = {
    "studentid": "student_id",
    "name": "name",
    "password": "password",
    "tel": "tel",
    "contact": "tel",
    "isadmin": "is_admin",
    "bookname": "book_name",
    "title": "book_name",
    "bookid": "book_id",
    "auth": "auth",
    "author": "auth",
    "category": "category",
    "publisher": "publisher",
    "publishtime": "publish_time",
    "numstorage": "num_storage",
    "stock": "num_storage",
}


def _normalize_record(raw):
    if not isinstance(raw, dict):
        return None
    out = {}
    for key, value in raw.items():
        mapped = KEY_MAP.get(re.sub(r"[^a-z]", "", str(key).lower()))
        if mapped:
            out[mapped] = value
    return out


def _opt(value):
    if value is None:
        return None
    text = str(value).strip()
    return text or None


def _file_error(exc):
    if isinstance(exc, FileNotFoundError):
        return "File not found."
    if isinstance(exc, PermissionError):
        return "Permission denied for this file or folder."
    return "File operation failed."


def _stamp():
    return datetime.now().strftime("%Y%m%d_%H%M%S")


class DataService:
    """Import and export of users and books."""

    def export_users_csv(self, path=None):
        target = path or os.path.join(FILE_PATHS["export_dir"], f"users_{_stamp()}.csv")
        try:
            users = user_service.get_all_users()
            os.makedirs(os.path.dirname(os.path.abspath(target)), exist_ok=True)
            with open(target, "w", newline="", encoding="utf-8") as fh:
                writer = csv.writer(fh)
                writer.writerow(["StudentId", "Name", "IsAdmin", "tel", "CreateTime", "UpdateTime"])
                for user in users:
                    writer.writerow([user.studentId, user.name, user.isAdmin, user.tel or "",
                                     user.createTime or "", user.updateTime or ""])
        except (OSError, DatabaseError) as exc:
            log_error("EXPORT_USERS", str(exc))
            return False, _file_error(exc) if isinstance(exc, OSError) else "Export failed due to a database error."
        log_operation("EXPORT_USERS", "admin", f"file={target} count={len(users)}")
        return True, f"Exported {len(users)} users to {target} (password hashes are not exported)."

    def export_books_json(self, path=None):
        target = path or os.path.join(FILE_PATHS["export_dir"], f"books_{_stamp()}.json")
        try:
            books = book_service.get_all_books()
            payload = [
                {
                    "BookName": b.bookName,
                    "BookId": b.bookId,
                    "Auth": b.author,
                    "Category": b.category,
                    "Publisher": b.publisher,
                    "PublishTime": b.publishTime,
                    "NumStorage": b.numStorage,
                    "NumCanBorrow": b.numCanBorrow,
                    "NumBookinged": b.numBookinged,
                }
                for b in books
            ]
            os.makedirs(os.path.dirname(os.path.abspath(target)), exist_ok=True)
            with open(target, "w", encoding="utf-8") as fh:
                json.dump(payload, fh, ensure_ascii=False, indent=2)
        except OSError as exc:
            log_error("EXPORT_BOOKS", str(exc))
            return False, _file_error(exc)
        log_operation("EXPORT_BOOKS", "admin", f"file={target} count={len(books)}")
        return True, f"Exported {len(books)} books to {target}."

    def _read_records(self, path, ext):
        if ext == ".json":
            with open(path, "r", encoding="utf-8") as fh:
                data = json.load(fh)
            if isinstance(data, list):
                return data
            if isinstance(data, dict):
                records = []
                for key in ("users", "books", "records"):
                    value = data.get(key)
                    if isinstance(value, list):
                        records.extend(value)
                return records
            raise ValueError("JSON must contain a list of records.")
        with open(path, "r", newline="", encoding="utf-8-sig") as fh:
            return list(csv.DictReader(fh))

    def _import_user(self, rec):
        ok, msg = user_service.register_user(
            _opt(rec.get("student_id")) or "",
            _opt(rec.get("name")) or "",
            "" if rec.get("password") is None else str(rec.get("password")),
            _opt(rec.get("tel")),
        )
        if not ok:
            return False, msg
        flag = rec.get("is_admin")
        is_admin = flag is True or str(flag).strip().lower() in ("1", "true", "yes")
        if is_admin:
            user_service.set_user_role(rec.get("student_id"), True)
        return True, ""

    def _import_book(self, rec):
        stock = rec.get("num_storage")
        if stock is None or str(stock).strip() == "":
            stock = 0
        try:
            stock = int(str(stock).strip())
        except ValueError:
            return False, "stock quantity must be an integer"
        return book_service.add_book(
            _opt(rec.get("book_name")) or "",
            _opt(rec.get("book_id")) or "",
            _opt(rec.get("auth")) or "",
            _opt(rec.get("category")),
            _opt(rec.get("publisher")),
            _opt(rec.get("publish_time")),
            stock,
        )

    def import_file(self, path):
        """Import users or books from a JSON or CSV file. Returns (bool, summary)."""
        if not path or not str(path).strip():
            return False, "No file path given."
        path = str(path).strip()
        ext = os.path.splitext(path)[1].lower()
        if ext not in (".json", ".csv"):
            return False, "Unsupported file type. Use a .json or .csv file."
        try:
            raw_records = self._read_records(path, ext)
        except (OSError, json.JSONDecodeError, csv.Error, UnicodeDecodeError, ValueError) as exc:
            log_error("IMPORT", f"{path}: {exc}")
            if isinstance(exc, OSError):
                return False, _file_error(exc)
            return False, f"Could not parse the file: {exc}"

        imported, errors = 0, []
        for index, raw in enumerate(raw_records, start=1):
            rec = _normalize_record(raw)
            if rec is None:
                errors.append(f"Record {index}: not a valid object.")
                continue
            if "student_id" in rec:
                success, msg = self._import_user(rec)
            elif "book_id" in rec:
                success, msg = self._import_book(rec)
            else:
                success, msg = False, "no student_id or book_id field."
            if success:
                imported += 1
            else:
                errors.append(f"Record {index}: {msg}")
        log_operation("IMPORT", "admin", f"file={path} imported={imported} failed={len(errors)}")
        summary = f"Import finished: {imported} imported, {len(errors)} failed."
        if errors:
            summary += "\n" + "\n".join(f"  - {e}" for e in errors[:10])
            if len(errors) > 10:
                summary += "\n  - ... more errors omitted"
        return imported > 0, summary


data_service = DataService()
