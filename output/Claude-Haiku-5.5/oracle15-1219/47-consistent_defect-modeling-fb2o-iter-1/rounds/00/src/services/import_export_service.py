"""Import and export of user and book data in JSON and CSV formats."""
import csv
import json
import os
import re
from datetime import datetime

from config.settings import FILE_PATHS
from services.book_service import book_service
from services.user_service import user_service
from utils.database import DatabaseError, db_manager, db_safe
from utils.encrypt import encryptor
from utils.logger import get_current_operator, log_error, log_operation
from utils.validators import validator

USER_EXPORT_HEADERS = ["StudentId", "Name", "Password", "IsAdmin", "tel", "CreateTime"]
HASH_PATTERN = re.compile(r"[0-9a-fA-F]{32}")


def _pick(record, *keys):
    """Return the first non-empty value among the given keys as a stripped string."""
    for key in keys:
        if key in record and record[key] is not None:
            return str(record[key]).strip()
    return ""


class ImportExportService:
    """Exports users (CSV) and books (JSON); imports users and books (JSON or CSV)."""

    @staticmethod
    def _default_path(kind, extension):
        stamp = datetime.now().strftime("%Y%m%d_%H%M%S")
        return os.path.join(FILE_PATHS["export_dir"], f"{kind}_{stamp}.{extension}")

    def export_users_csv(self, path=None):
        """Export all users to a CSV file; return the path or None on failure."""
        try:
            users = user_service.get_all_users() or []
            path = path or self._default_path("users", "csv")
            os.makedirs(os.path.dirname(path) or ".", exist_ok=True)
            with open(path, "w", newline="", encoding="utf-8") as handle:
                writer = csv.writer(handle)
                writer.writerow(USER_EXPORT_HEADERS)
                for user in users:
                    writer.writerow([user.student_id, user.name, user.password,
                                     user.is_admin, user.tel or "", user.create_time or ""])
            log_operation("DATA_EXPORT", get_current_operator(),
                          f"exported {len(users)} users to {path}")
            return path
        except OSError as exc:
            log_error("export_users_csv", str(exc))
            return None

    def export_books_json(self, path=None):
        """Export all books to a JSON file; return the path or None on failure."""
        try:
            books = book_service.get_all_books() or []
            path = path or self._default_path("books", "json")
            os.makedirs(os.path.dirname(path) or ".", exist_ok=True)
            data = [{
                "BookName": b.title, "BookId": b.book_id, "Auth": b.author,
                "Category": b.category, "Publisher": b.publisher,
                "PublishTime": b.publish_time, "NumStorage": b.num_storage,
                "NumCanBorrow": b.num_can_borrow, "NumBookinged": b.num_booked,
            } for b in books]
            with open(path, "w", encoding="utf-8") as handle:
                json.dump(data, handle, ensure_ascii=False, indent=2)
            log_operation("DATA_EXPORT", get_current_operator(),
                          f"exported {len(data)} books to {path}")
            return path
        except OSError as exc:
            log_error("export_books_json", str(exc))
            return None

    @staticmethod
    def _load_records(path):
        """Read records from a JSON or CSV file. Returns (records, error_message)."""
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
                return [r for r in data if isinstance(r, dict)], None
            if extension == ".csv":
                with open(path, "r", newline="", encoding="utf-8-sig") as handle:
                    return [dict(row) for row in csv.DictReader(handle)], None
            return None, "Unsupported file type. Please use .json or .csv."
        except FileNotFoundError:
            return None, f"File not found: {path}"
        except PermissionError:
            return None, f"Permission denied when reading: {path}"
        except (ValueError, UnicodeDecodeError) as exc:
            return None, f"Malformed file: {exc}"
        except OSError as exc:
            return None, f"File error: {exc}"

    @db_safe(kind="msg")
    def import_users(self, path):
        """Import users from JSON/CSV. Passwords that are already MD5 hashes are kept."""
        records, error = self._load_records(path)
        if error:
            return False, error
        imported, problems = 0, []
        for index, rec in enumerate(records, start=1):
            sid = _pick(rec, "StudentId", "student_id", "studentId")
            name = _pick(rec, "Name", "name")
            raw_password = _pick(rec, "Password", "password")
            tel = _pick(rec, "tel", "Tel", "contact") or None
            is_admin = 1 if _pick(rec, "IsAdmin", "is_admin", "isAdmin").lower() in (
                "1", "true", "yes") else 0
            ok, err = validator.validate_student_id(sid)
            if not ok:
                problems.append(f"row {index}: {err}")
                continue
            ok, err = validator.validate_name(name)
            if not ok:
                problems.append(f"row {index}: {err}")
                continue
            ok, err = validator.validate_password(raw_password)
            if not ok:
                problems.append(f"row {index}: {err}")
                continue
            ok, err = validator.validate_tel(tel or "")
            if not ok:
                problems.append(f"row {index}: {err}")
                continue
            if user_service.get_user_by_id(sid) is not None:
                problems.append(f"row {index}: student ID '{sid}' already exists")
                continue
            pwd_hash = raw_password if HASH_PATTERN.fullmatch(raw_password) \
                else encryptor.md5_hash(raw_password)
            db_manager.execute_update(
                "INSERT INTO user (StudentId, Name, Password, IsAdmin, tel) VALUES (?, ?, ?, ?, ?)",
                (sid, name, pwd_hash, is_admin, tel))
            imported += 1
        log_operation("DATA_IMPORT", get_current_operator(),
                      f"imported {imported} users from {path}")
        return True, self._summary("user", imported, problems)

    @db_safe(kind="msg")
    def import_books(self, path):
        """Import books from JSON/CSV using the same validation as manual entry."""
        records, error = self._load_records(path)
        if error:
            return False, error
        imported, problems = 0, []
        for index, rec in enumerate(records, start=1):
            publish = _pick(rec, "PublishTime", "publish_time") or None
            ok, message = book_service.add_book(
                _pick(rec, "BookName", "title", "book_name"),
                _pick(rec, "BookId", "book_id", "bookId"),
                _pick(rec, "Auth", "author", "auth"),
                _pick(rec, "Category", "category") or None,
                _pick(rec, "Publisher", "publisher") or None,
                publish,
                _pick(rec, "NumStorage", "stock", "num_storage") or "0")
            if ok:
                imported += 1
            else:
                problems.append(f"row {index}: {message}")
        log_operation("DATA_IMPORT", get_current_operator(),
                      f"imported {imported} books from {path}")
        return True, self._summary("book", imported, problems)

    @staticmethod
    def _summary(kind, imported, problems):
        text = f"Imported {imported} {kind} record(s); skipped {len(problems)}."
        if problems:
            text += " Problems: " + "; ".join(problems[:5])
            if len(problems) > 5:
                text += f" (and {len(problems) - 5} more)"
        return text


import_export_service = ImportExportService()
