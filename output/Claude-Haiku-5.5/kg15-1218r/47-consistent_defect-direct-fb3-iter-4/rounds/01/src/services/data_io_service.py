"""Import and export of user and book data in JSON and CSV formats."""
import csv
import json
import os
import re

from services.auth_service import auth_service
from services.book_service import book_service
from services.user_service import user_service
from utils.database import DatabaseError, db_manager
from utils.encrypt import encryptor
from utils.logger import log_error, log_operation
from utils.validators import validator

USER_EXPORT_FIELDS = ["StudentId", "Name", "IsAdmin", "tel", "CreateTime"]
BOOK_EXPORT_FIELDS = ["BookName", "BookId", "Auth", "Category", "Publisher", "PublishTime",
                      "NumStorage", "NumCanBorrow", "NumBookinged"]
HASH_RE = re.compile(r"[0-9a-fA-F]{32}")


def _text(value):
    return "" if value is None else str(value).strip()


def _actor():
    return auth_service.current_student_id() or "guest"


def _parse_flag(value):
    if isinstance(value, bool):
        return 1 if value else 0
    return 1 if _text(value).lower() in ("1", "true", "yes", "y", "admin") else 0


class DataIOService:
    # ----- writing ----------------------------------------------------------
    def _write_records(self, path, fmt, fields, records):
        if fmt not in ("json", "csv"):
            return False
        try:
            directory = os.path.dirname(os.path.abspath(path))
            os.makedirs(directory, exist_ok=True)
            with open(path, "w", encoding="utf-8", newline="") as handle:
                if fmt == "json":
                    json.dump(records, handle, ensure_ascii=False, indent=2, default=str)
                else:
                    writer = csv.DictWriter(handle, fieldnames=fields, extrasaction="ignore")
                    writer.writeheader()
                    writer.writerows(records)
            return True
        except (OSError, ValueError, TypeError, csv.Error) as exc:
            log_error("file export", f"{path}: {exc}")
            return False

    def export_users(self, path, fmt="csv"):
        fmt = (fmt or "csv").lower()
        try:
            rows = db_manager.execute_query(
                f"SELECT {', '.join(USER_EXPORT_FIELDS)} FROM user ORDER BY StudentId"
            )
        except DatabaseError:
            return False, "Could not read users from the database."
        if not self._write_records(path, fmt, USER_EXPORT_FIELDS, rows):
            return False, f"Could not write '{path}'. Check the path, format and permissions."
        log_operation("export users", _actor(), f"Exported {len(rows)} users to {path}")
        return True, f"Exported {len(rows)} user(s) to {path} (passwords are never exported)."

    def export_books(self, path, fmt="json"):
        fmt = (fmt or "json").lower()
        try:
            rows = db_manager.execute_query(
                f"SELECT {', '.join(BOOK_EXPORT_FIELDS)} FROM book ORDER BY BookId"
            )
        except DatabaseError:
            return False, "Could not read books from the database."
        if not self._write_records(path, fmt, BOOK_EXPORT_FIELDS, rows):
            return False, f"Could not write '{path}'. Check the path, format and permissions."
        log_operation("export books", _actor(), f"Exported {len(rows)} books to {path}")
        return True, f"Exported {len(rows)} book(s) to {path}."

    # ----- reading ----------------------------------------------------------
    def _read_records(self, path):
        """Return (records, None) on success or (None, error_message) on failure."""
        ext = os.path.splitext(path)[1].lower().lstrip(".")
        try:
            if ext == "json":
                with open(path, "r", encoding="utf-8") as handle:
                    data = json.load(handle)
                if isinstance(data, dict):
                    for key in ("users", "books", "records", "data"):
                        if isinstance(data.get(key), list):
                            data = data[key]
                            break
                    else:
                        return None, "JSON file must contain a list of records."
                if not isinstance(data, list):
                    return None, "JSON file must contain a list of records."
                return [row for row in data if isinstance(row, dict)], None
            if ext == "csv":
                with open(path, "r", encoding="utf-8-sig", newline="") as handle:
                    reader = csv.DictReader(handle)
                    records = []
                    for row in reader:
                        records.append({
                            (k or "").strip(): (v.strip() if isinstance(v, str) else v)
                            for k, v in row.items() if k
                        })
                return records, None
            return None, "Unsupported file format. Use a .json or .csv file."
        except FileNotFoundError:
            log_error("file import", f"File not found: {path}")
            return None, f"File not found: {path}"
        except PermissionError:
            log_error("file import", f"Permission denied: {path}")
            return None, f"Permission denied while reading: {path}"
        except (OSError, ValueError, csv.Error) as exc:
            log_error("file import", f"{path}: {exc}")
            return None, "The file could not be parsed. Check its format and encoding."

    def import_users(self, path):
        records, error = self._read_records(path)
        if records is None:
            return False, error
        added, skipped, errors = 0, 0, []
        for index, row in enumerate(records, start=1):
            student_id = _text(row.get("StudentId"))
            name = _text(row.get("Name"))
            tel = _text(row.get("tel") or row.get("Tel") or row.get("Contact")) or None
            raw_password = _text(row.get("Password"))
            is_admin = _parse_flag(row.get("IsAdmin"))
            ok, err = validator.validate_student_id(student_id)
            if not ok:
                errors.append(f"row {index}: {err}")
                continue
            ok, err = validator.validate_name(name)
            if not ok:
                errors.append(f"row {index}: {err}")
                continue
            ok, err = validator.validate_tel(tel or "")
            if not ok:
                errors.append(f"row {index}: {err}")
                continue
            if user_service.get_user_by_id(student_id) is not None:
                skipped += 1
                continue
            if HASH_RE.fullmatch(raw_password):
                stored = raw_password.lower()
            else:
                ok, err = validator.validate_password(raw_password)
                if not ok:
                    errors.append(f"row {index}: {err}")
                    continue
                stored = encryptor.md5_hash(raw_password)
            try:
                db_manager.execute_update(
                    "INSERT INTO user (StudentId, Name, Password, IsAdmin, tel) VALUES (?, ?, ?, ?, ?)",
                    (student_id, name, stored, is_admin, tel),
                )
                added += 1
            except DatabaseError:
                errors.append(f"row {index}: database error")
        log_operation("import users", _actor(), f"Imported from {path}: {added} added, {skipped} skipped")
        summary = f"User import finished: {added} added, {skipped} skipped (already exist), {len(errors)} error(s)."
        if errors:
            summary += " First errors: " + "; ".join(errors[:5])
        return True, summary

    def import_books(self, path):
        records, error = self._read_records(path)
        if records is None:
            return False, error
        added, skipped, errors = 0, 0, []
        for index, row in enumerate(records, start=1):
            book_id = _text(row.get("BookId"))
            if book_id and book_service.get_book_by_id(book_id) is not None:
                skipped += 1
                continue
            ok, msg = book_service.add_book(
                book_name=_text(row.get("BookName")),
                book_id=book_id,
                auth=_text(row.get("Auth")),
                category=_text(row.get("Category")) or None,
                publisher=_text(row.get("Publisher")) or None,
                publish_time=_text(row.get("PublishTime")) or None,
                num_storage=_text(row.get("NumStorage")) or 0,
            )
            if ok:
                added += 1
            else:
                errors.append(f"row {index}: {msg}")
        log_operation("import books", _actor(), f"Imported from {path}: {added} added, {skipped} skipped")
        summary = f"Book import finished: {added} added, {skipped} skipped (already exist), {len(errors)} error(s)."
        if errors:
            summary += " First errors: " + "; ".join(errors[:5])
        return True, summary


# Imported lazily-bound name used in import_users (kept at module level for clarity).
from services.user_service import user_service  # noqa: E402

data_io_service = DataIOService()
