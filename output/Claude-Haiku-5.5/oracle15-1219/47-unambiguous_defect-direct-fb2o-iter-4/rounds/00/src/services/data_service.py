"""Data import and export in JSON and CSV formats."""
import csv
import json
import os
import re
from datetime import datetime

from config.settings import EXPORT_DIR
from services.book_service import book_service
from utils.database import DatabaseError, db_manager
from utils.encrypt import encryptor
from utils.logger import log_error, log_operation
from utils.validators import validator

USER_EXPORT_FIELDS = ["StudentId", "Name", "IsAdmin", "tel", "CreateTime", "UpdateTime"]
BOOK_EXPORT_FIELDS = ["BookName", "BookId", "Auth", "Category", "Publisher", "PublishTime",
                      "NumStorage", "NumCanBorrow", "NumBookinged"]
_HASH_RE = re.compile(r"^[0-9a-fA-F]{32}$")


def _default_path(prefix, extension):
    try:
        os.makedirs(EXPORT_DIR, exist_ok=True)
    except OSError:
        pass
    stamp = datetime.now().strftime("%Y%m%d_%H%M%S")
    return os.path.join(EXPORT_DIR, f"{prefix}_{stamp}.{extension}")


def _file_error_message(exc):
    if isinstance(exc, FileNotFoundError):
        return "File not found."
    if isinstance(exc, PermissionError):
        return "Permission denied while accessing the file."
    return "File operation failed."


def _normalize_record(record):
    result = {}
    for key, value in record.items():
        if key is None:
            continue
        result[str(key).strip().lower()] = "" if value is None else value
    return result


def _to_bool(value):
    if isinstance(value, bool):
        return value
    if isinstance(value, (int, float)):
        return value == 1
    return str(value).strip().lower() in ("1", "true", "yes", "y", "admin")


class DataService:
    def export_users_csv(self, path=None):
        """Export user data (password hashes are excluded for safety)."""
        target = path or _default_path("users", "csv")
        try:
            users = db_manager.execute_query(
                "SELECT StudentId, Name, IsAdmin, tel, CreateTime, UpdateTime FROM user ORDER BY StudentId"
            )
            with open(target, "w", newline="", encoding="utf-8-sig") as handle:
                writer = csv.DictWriter(handle, fieldnames=USER_EXPORT_FIELDS)
                writer.writeheader()
                writer.writerows(users)
        except OSError as exc:
            log_error("export_users_csv", str(exc))
            return False, _file_error_message(exc)
        log_operation("export_users", "admin", f"count={len(users)} file={target}")
        return True, f"Exported {len(users)} user(s) to {target}"

    def _export_books(self, path, extension):
        target = path or _default_path("books", extension)
        try:
            books = book_service.get_all_books()
            with open(target, "w", newline="", encoding="utf-8-sig") as handle:
                if extension == "json":
                    json.dump(books, handle, ensure_ascii=False, indent=2, default=str)
                else:
                    writer = csv.DictWriter(handle, fieldnames=BOOK_EXPORT_FIELDS, extrasaction="ignore")
                    writer.writeheader()
                    writer.writerows(books)
        except OSError as exc:
            log_error("export_books", str(exc))
            return False, _file_error_message(exc)
        log_operation("export_books", "admin", f"count={len(books)} file={target}")
        return True, f"Exported {len(books)} book(s) to {target}"

    def export_books_json(self, path=None):
        return self._export_books(path, "json")

    def export_books_csv(self, path=None):
        return self._export_books(path, "csv")

    def _read_records(self, path):
        if not os.path.isfile(path):
            raise FileNotFoundError(path)
        extension = os.path.splitext(path)[1].lower()
        if extension == ".json":
            with open(path, encoding="utf-8-sig") as handle:
                data = json.load(handle)
            if isinstance(data, dict):
                for key in ("users", "books", "data", "records"):
                    if isinstance(data.get(key), list):
                        data = data[key]
                        break
                else:
                    raise ValueError("JSON file must contain a list of records.")
            if not isinstance(data, list):
                raise ValueError("JSON file must contain a list of records.")
            return [_normalize_record(item) for item in data if isinstance(item, dict)]
        if extension == ".csv":
            with open(path, newline="", encoding="utf-8-sig") as handle:
                return [_normalize_record(row) for row in csv.DictReader(handle)]
        raise ValueError("Unsupported file type. Use .json or .csv.")

    def import_users(self, path):
        """Import users from JSON or CSV. Existing student IDs are skipped."""
        try:
            records = self._read_records(path)
        except (OSError, ValueError) as exc:
            log_error("import_users", str(exc))
            if isinstance(exc, OSError):
                return False, _file_error_message(exc)
            return False, "Invalid file format: " + str(exc)

        added, skipped, problems = 0, 0, []
        for index, record in enumerate(records, start=1):
            sid = validator.clean(record.get("studentid"))
            name = validator.clean(record.get("name"))
            password = validator.clean(record.get("password"))
            tel = validator.clean(record.get("tel")) or None
            is_admin = _to_bool(record.get("isadmin", 0))
            hashed = bool(_HASH_RE.match(password))
            checks = [validator.validate_student_id(sid), validator.validate_name(name),
                      validator.validate_contact(tel or "")]
            if not hashed:
                checks.append(validator.validate_password(password))
            failed = next((error for ok, error in checks if not ok), None)
            if failed:
                skipped += 1
                problems.append(f"record {index}: {failed}")
                continue
            exists = db_manager.execute_query("SELECT StudentId FROM user WHERE StudentId = ?", (sid,))
            if exists:
                skipped += 1
                continue
            stored = password.lower() if hashed else encryptor.md5_hash(password)
            try:
                db_manager.execute_update(
                    "INSERT INTO user (StudentId, Name, Password, IsAdmin, tel) VALUES (?, ?, ?, ?, ?)",
                    (sid, name, stored, 1 if is_admin else 0, tel),
                )
                added += 1
            except DatabaseError:
                skipped += 1
        log_operation("import_users", "admin", f"added={added} skipped={skipped} file={path}")
        message = f"User import finished: {added} added, {skipped} skipped."
        if problems:
            message += " Problems: " + "; ".join(problems[:5])
        return True, message

    def import_books(self, path):
        """Import books from JSON or CSV. Duplicate or invalid records are skipped."""
        try:
            records = self._read_records(path)
        except (OSError, ValueError) as exc:
            log_error("import_books", str(exc))
            if isinstance(exc, OSError):
                return False, _file_error_message(exc)
            return False, "Invalid file format: " + str(exc)

        added, skipped, problems = 0, 0, []
        for index, record in enumerate(records, start=1):
            ok, message = book_service.add_book(
                record.get("bookname", ""),
                record.get("bookid", ""),
                record.get("auth", ""),
                record.get("category", "") or None,
                record.get("publisher", "") or None,
                record.get("publishtime", "") or None,
                validator.clean(record.get("numstorage", "")) or "0",
            )
            if ok:
                added += 1
            else:
                skipped += 1
                problems.append(f"record {index}: {message}")
        log_operation("import_books", "admin", f"added={added} skipped={skipped} file={path}")
        message = f"Book import finished: {added} added, {skipped} skipped."
        if problems:
            message += " Problems: " + "; ".join(problems[:5])
        return True, message


data_service = DataService()
