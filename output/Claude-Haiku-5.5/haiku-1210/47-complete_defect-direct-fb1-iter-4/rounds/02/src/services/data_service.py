"""Batch import and export of user and book data (JSON and CSV)."""

import csv
import json
import os
import re

from config.settings import DEFAULT_IMPORT_PASSWORD, FILE_PATHS
from services.auth_service import current_actor
from services.book_service import book_service
from services.user_service import user_service
from utils.database import DatabaseError, db_manager
from utils.encrypt import encryptor
from utils.logger import log_error, log_operation
from utils.validators import validator

USER_EXPORT_FIELDS = ["StudentId", "Name", "Password", "IsAdmin", "tel", "CreateTime", "UpdateTime"]
BOOK_EXPORT_FIELDS = ["BookName", "BookId", "Auth", "Category", "Publisher", "PublishTime",
                      "NumStorage", "NumCanBorrow", "NumBookinged"]

BOOK_ALIASES = {
    "BookName": ("bookname", "book_name", "title", "name"),
    "BookId": ("bookid", "book_id", "id", "isbn"),
    "Auth": ("auth", "author"),
    "Category": ("category", "class"),
    "Publisher": ("publisher", "press"),
    "PublishTime": ("publishtime", "publish_time", "publication_time", "publishdate"),
    "NumStorage": ("numstorage", "num_storage", "stock", "quantity"),
}
USER_ALIASES = {
    "StudentId": ("studentid", "student_id", "id"),
    "Name": ("name", "username"),
    "Password": ("password", "passwd", "pwd"),
    "tel": ("tel", "telephone", "phone", "contact", "email"),
    "IsAdmin": ("isadmin", "is_admin", "admin", "role"),
}

_MD5_RE = re.compile(r"[0-9a-fA-F]{32}")


def _clean(value):
    return "" if value is None else str(value).strip()


def _normalize_record(record, aliases):
    lowered = {str(key).strip().lower(): value for key, value in record.items()}
    result = {}
    for field, names in aliases.items():
        value = None
        for name in (field.lower(),) + tuple(names):
            if name in lowered:
                value = lowered[name]
                break
        result[field] = value
    return result


def _file_error_message(exc, path):
    if isinstance(exc, FileNotFoundError):
        return f"File not found: {path}"
    if isinstance(exc, PermissionError):
        return f"Permission denied: {path}"
    return f"File operation failed: {exc.__class__.__name__}"


def _format_of(path, default):
    extension = os.path.splitext(path)[1].lower()
    if extension == ".json":
        return "json"
    if extension == ".csv":
        return "csv"
    return default


def _load_records(path, container_keys):
    """Read JSON or CSV records. Returns (records, error_message)."""
    lower = path.lower()
    try:
        if lower.endswith(".json"):
            with open(path, "r", encoding="utf-8") as handle:
                data = json.load(handle)
            if isinstance(data, dict):
                for key in tuple(container_keys) + ("data", "records"):
                    if isinstance(data.get(key), list):
                        data = data[key]
                        break
                else:
                    data = [data]
            if not isinstance(data, list):
                return None, "Invalid JSON structure: expected a list of records."
            records = [item for item in data if isinstance(item, dict)]
        elif lower.endswith(".csv"):
            with open(path, "r", encoding="utf-8-sig", newline="") as handle:
                records = list(csv.DictReader(handle))
        else:
            return None, "Unsupported file type. Use a .json or .csv file."
        return records, None
    except (OSError, UnicodeDecodeError) as exc:
        return None, _file_error_message(exc, path)
    except ValueError as exc:
        return None, f"Invalid file content: {exc}"


def _summary(kind, added, skipped):
    lines = [f"Import finished: {added} {kind}(s) added, {len(skipped)} skipped."]
    for item in skipped[:5]:
        lines.append(f"  - {item}")
    if len(skipped) > 5:
        lines.append(f"  ... and {len(skipped) - 5} more.")
    return "\n".join(lines)


class DataService:
    """Import/export operations for users and books."""

    # ----------------------------------------------------------- export
    def export_users(self, path=None):
        target = path or os.path.join(FILE_PATHS["export_dir"], "users.csv")
        fmt = _format_of(target, default="csv")
        try:
            rows = db_manager.execute_query(
                "SELECT StudentId, Name, Password, IsAdmin, tel, CreateTime, UpdateTime "
                "FROM user ORDER BY StudentId")
            self._write(target, fmt, rows, USER_EXPORT_FIELDS)
        except DatabaseError:
            return False, "Export failed: database error."
        except OSError as exc:
            return False, _file_error_message(exc, target)
        log_operation("EXPORT_USERS", current_actor(), f"{len(rows)} users exported to {target}")
        return True, f"Exported {len(rows)} user(s) to {target}."

    def export_books(self, path=None):
        target = path or os.path.join(FILE_PATHS["export_dir"], "books.json")
        fmt = _format_of(target, default="json")
        try:
            rows = book_service.get_all_books()
            self._write(target, fmt, rows, BOOK_EXPORT_FIELDS)
        except OSError as exc:
            return False, _file_error_message(exc, target)
        log_operation("EXPORT_BOOKS", current_actor(), f"{len(rows)} books exported to {target}")
        return True, f"Exported {len(rows)} book(s) to {target}."

    @staticmethod
    def _write(path, fmt, rows, fields):
        directory = os.path.dirname(os.path.abspath(path))
        os.makedirs(directory, exist_ok=True)
        if fmt == "csv":
            with open(path, "w", encoding="utf-8", newline="") as handle:
                writer = csv.DictWriter(handle, fieldnames=fields, extrasaction="ignore")
                writer.writeheader()
                for row in rows:
                    writer.writerow({key: row.get(key) for key in fields})
        else:
            payload = [{key: row.get(key) for key in fields} for row in rows]
            with open(path, "w", encoding="utf-8") as handle:
                json.dump(payload, handle, ensure_ascii=False, indent=2, default=str)

    # ----------------------------------------------------------- import
    def import_books(self, path):
        records, error = _load_records(path, ("books",))
        if error:
            return False, error
        added = 0
        skipped = []
        for index, raw in enumerate(records, start=1):
            rec = _normalize_record(raw, BOOK_ALIASES)
            ok, message = book_service.add_book(
                _clean(rec["BookName"]),
                _clean(rec["BookId"]),
                _clean(rec["Auth"]),
                category=_clean(rec["Category"]) or None,
                publisher=_clean(rec["Publisher"]) or None,
                publish_time=_clean(rec["PublishTime"]) or None,
                num_storage=_clean(rec["NumStorage"]) or "0",
            )
            if ok:
                added += 1
            else:
                skipped.append(f"record {index}: {message}")
        log_operation("IMPORT_BOOKS", current_actor(), f"{added} books imported from {path}")
        return True, _summary("book", added, skipped)

    def import_users(self, path):
        records, error = _load_records(path, ("users",))
        if error:
            return False, error
        added = 0
        skipped = []
        for index, raw in enumerate(records, start=1):
            rec = _normalize_record(raw, USER_ALIASES)
            sid = _clean(rec["StudentId"])
            ok, message = validator.validate_student_id(sid)
            if not ok:
                skipped.append(f"record {index}: {message}")
                continue
            name = _clean(rec["Name"])
            ok, message = validator.validate_name(name)
            if not ok:
                skipped.append(f"record {index} ({sid}): {message}")
                continue
            if user_service.get_user_by_id(sid) is not None:
                skipped.append(f"record {index}: {sid} already exists")
                continue

            raw_password = _clean(rec["Password"])
            if not raw_password:
                password_hash = encryptor.md5_hash(DEFAULT_IMPORT_PASSWORD)
            elif _MD5_RE.fullmatch(raw_password):
                password_hash = raw_password.lower()
            else:
                ok, message = validator.validate_password(raw_password)
                if not ok:
                    skipped.append(f"record {index} ({sid}): {message}")
                    continue
                password_hash = encryptor.md5_hash(raw_password)

            contact = _clean(rec["tel"]) or None
            ok, message = validator.validate_contact(contact or "")
            if not ok:
                skipped.append(f"record {index} ({sid}): {message}")
                continue

            is_admin = 1 if _clean(rec["IsAdmin"]).lower() in ("1", "true", "yes", "y", "admin") else 0
            try:
                db_manager.execute_update(
                    "INSERT INTO user (StudentId, Name, Password, IsAdmin, tel) VALUES (?, ?, ?, ?, ?)",
                    (sid, name, password_hash, is_admin, contact),
                )
                added += 1
            except DatabaseError:
                skipped.append(f"record {index} ({sid}): database error")
        log_operation("IMPORT_USERS", current_actor(), f"{added} users imported from {path}")
        return True, _summary("user", added, skipped)


data_service = DataService()
