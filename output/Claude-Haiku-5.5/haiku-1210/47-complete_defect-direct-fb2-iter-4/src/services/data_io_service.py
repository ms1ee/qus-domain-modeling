"""Import and export of user and book data in JSON and CSV formats."""
import csv
import json
import os
import re
from datetime import datetime

from config.settings import FILE_PATHS
from services.auth_service import auth_service
from services.book_service import book_service
from utils.database import DatabaseError, db_manager
from utils.encrypt import encryptor
from utils.logger import log_error, log_operation
from utils.validators import validator

BOOK_ALIASES = {
    "bookname": "BookName",
    "title": "BookName",
    "bookid": "BookId",
    "id": "BookId",
    "isbn": "BookId",
    "auth": "Auth",
    "author": "Auth",
    "category": "Category",
    "publisher": "Publisher",
    "publishtime": "PublishTime",
    "publishdate": "PublishTime",
    "numstorage": "NumStorage",
    "stock": "NumStorage",
    "quantity": "NumStorage",
}

USER_ALIASES = {
    "studentid": "StudentId",
    "id": "StudentId",
    "name": "Name",
    "password": "Password",
    "isadmin": "IsAdmin",
    "admin": "IsAdmin",
    "tel": "tel",
    "contact": "tel",
    "phone": "tel",
}

USER_EXPORT_FIELDS = ["StudentId", "Name", "Password", "IsAdmin", "tel"]
_MD5_RE = re.compile(r"[0-9a-fA-F]{32}")


def _text(value):
    return "" if value is None else str(value).strip()


class DataIOService:
    @staticmethod
    def _export_path(name, extension, path):
        if path:
            return path
        stamp = datetime.now().strftime("%Y%m%d_%H%M%S")
        return os.path.join(FILE_PATHS["export_dir"], f"{name}_{stamp}.{extension}")

    def export_books_json(self, path=None):
        """Export all book data as JSON. Returns the file path or None on failure."""
        try:
            books = book_service.get_all_books()
            target = self._export_path("books", "json", path)
            os.makedirs(os.path.dirname(os.path.abspath(target)), exist_ok=True)
            with open(target, "w", encoding="utf-8") as handle:
                json.dump(books, handle, ensure_ascii=False, indent=2, default=str)
            log_operation("EXPORT_BOOKS", auth_service.current_student_id(), f"{len(books)} records -> {target}")
            return target
        except (OSError, DatabaseError, TypeError, ValueError) as exc:
            log_error("export books", str(exc))
            return None

    def export_users_csv(self, path=None):
        """Export user data as CSV. Returns the file path or None on failure."""
        try:
            rows = db_manager.execute_query(
                "SELECT StudentId, Name, Password, IsAdmin, tel FROM user ORDER BY StudentId"
            )
            target = self._export_path("users", "csv", path)
            os.makedirs(os.path.dirname(os.path.abspath(target)), exist_ok=True)
            with open(target, "w", encoding="utf-8", newline="") as handle:
                writer = csv.DictWriter(handle, fieldnames=USER_EXPORT_FIELDS)
                writer.writeheader()
                writer.writerows(rows)
            log_operation("EXPORT_USERS", auth_service.current_student_id(), f"{len(rows)} records -> {target}")
            return target
        except (OSError, DatabaseError, csv.Error, ValueError) as exc:
            log_error("export users", str(exc))
            return None

    @staticmethod
    def _read_records(path):
        extension = os.path.splitext(path)[1].lower()
        if extension not in (".json", ".csv"):
            raise ValueError("Unsupported file type. Use a .json or .csv file.")
        with open(path, "r", encoding="utf-8-sig", newline="") as handle:
            if extension == ".csv":
                return [row for row in csv.DictReader(handle)]
            data = json.load(handle)
        if isinstance(data, dict):
            lists = [value for value in data.values() if isinstance(value, list)]
            if not lists:
                raise ValueError("The JSON object does not contain a list of records.")
            data = lists[0]
        if not isinstance(data, list):
            raise ValueError("The JSON content must be a list of records.")
        return [item for item in data if isinstance(item, dict)]

    @staticmethod
    def _normalise(raw, aliases):
        result = {}
        for key, value in raw.items():
            if key is None:
                continue
            target = aliases.get(str(key).strip().lower().replace("_", "").replace(" ", ""))
            if target:
                result[target] = value.strip() if isinstance(value, str) else value
        return result

    @staticmethod
    def _summary(kind, imported, total, errors):
        text = f"Imported {imported} of {total} {kind} record(s)."
        if errors:
            text += " Skipped: " + "; ".join(errors[:5])
            if len(errors) > 5:
                text += f" ... ({len(errors)} problems in total)"
        return text

    def import_books(self, path):
        """Import books from a JSON or CSV file. Returns (success, message)."""
        try:
            records = self._read_records(path)
        except FileNotFoundError:
            return False, f"File not found: {path}"
        except PermissionError:
            return False, f"Permission denied when reading: {path}"
        except (ValueError, csv.Error) as exc:
            return False, f"Invalid file content: {exc}"
        except OSError as exc:
            log_error("import books", str(exc))
            return False, f"Cannot read the file: {exc}"
        imported, errors = 0, []
        for index, raw in enumerate(records, start=1):
            record = self._normalise(raw, BOOK_ALIASES)
            ok, message = book_service.add_book(
                record.get("BookName"),
                record.get("BookId"),
                record.get("Auth"),
                record.get("Category") or None,
                record.get("Publisher") or None,
                record.get("PublishTime") or None,
                record.get("NumStorage") or 0,
            )
            if ok:
                imported += 1
            else:
                errors.append(f"record {index}: {message}")
        return True, self._summary("book", imported, len(records), errors)

    def import_users(self, path):
        """Import users from a JSON or CSV file. Plain passwords are hashed; MD5 hashes are kept."""
        try:
            records = self._read_records(path)
        except FileNotFoundError:
            return False, f"File not found: {path}"
        except PermissionError:
            return False, f"Permission denied when reading: {path}"
        except (ValueError, csv.Error) as exc:
            return False, f"Invalid file content: {exc}"
        except OSError as exc:
            log_error("import users", str(exc))
            return False, f"Cannot read the file: {exc}"
        imported, errors = 0, []
        for index, raw in enumerate(records, start=1):
            record = self._normalise(raw, USER_ALIASES)
            sid = _text(record.get("StudentId"))
            name = _text(record.get("Name"))
            password = _text(record.get("Password"))
            tel = _text(record.get("tel")) or None
            checks = (
                validator.validate_student_id(sid),
                validator.validate_name(name),
                validator.validate_password(password),
                validator.validate_tel(tel),
            )
            failed = next((message for ok, message in checks if not ok), None)
            if failed:
                errors.append(f"record {index}: {failed}")
                continue
            try:
                if db_manager.execute_query("SELECT 1 FROM user WHERE StudentId = ?", (sid,)):
                    errors.append(f"record {index}: user {sid} already exists")
                    continue
                pwd_hash = password if _MD5_RE.fullmatch(password) else encryptor.md5_hash(password)
                is_admin = 1 if _text(record.get("IsAdmin")).lower() in ("1", "true", "yes", "y") else 0
                db_manager.execute_update(
                    "INSERT INTO user (StudentId, Name, Password, IsAdmin, tel) VALUES (?, ?, ?, ?, ?)",
                    (sid, name, pwd_hash, is_admin, tel),
                )
                imported += 1
            except DatabaseError as exc:
                errors.append(f"record {index}: {exc}")
        log_operation("IMPORT_USERS", auth_service.current_student_id(), f"{imported} imported from {path}")
        return True, self._summary("user", imported, len(records), errors)


data_io_service = DataIOService()
