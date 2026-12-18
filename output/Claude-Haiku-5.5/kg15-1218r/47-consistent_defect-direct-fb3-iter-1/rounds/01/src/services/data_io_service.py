"""Import and export of user and book data in JSON and CSV formats."""
import csv
import json
import os

from services.auth_service import auth_service
from services.book_service import book_service
from services.user_service import user_service
from utils.encrypt import encryptor
from utils.logger import log_error, log_operation
from utils.validators import validator

USER_EXPORT_FIELDS = ["StudentId", "Name", "IsAdmin", "tel", "CreateTime"]
BOOK_EXPORT_FIELDS = [
    "BookName", "BookId", "Auth", "Category", "Publisher", "PublishTime",
    "NumStorage", "NumCanBorrow", "NumBookinged",
]
IMPORT_FAILURE = "Could not read the file. Check that it exists, is a .json or .csv file, and is readable."


def _text(value):
    return "" if value is None else str(value).strip()


def _is_hex_md5(value):
    return len(value) == 32 and all(c in "0123456789abcdefABCDEF" for c in value)


class DataIOService:
    """Batch import/export of user and book records."""

    def export_users(self, path, fmt="csv"):
        """Export users (passwords are never exported). Returns (success, message)."""
        return self._export(user_service.get_all_users(), path, fmt, USER_EXPORT_FIELDS, "user")

    def export_books(self, path, fmt="json"):
        """Export books. Returns (success, message)."""
        return self._export(book_service.get_all_books(), path, fmt, BOOK_EXPORT_FIELDS, "book")

    def _export(self, rows, path, fmt, fields, label):
        fmt = _text(fmt).lower()
        if fmt not in ("csv", "json"):
            return False, "Unsupported format. Use csv or json."
        if not _text(path):
            return False, "An output file path is required."
        try:
            directory = os.path.dirname(os.path.abspath(path))
            os.makedirs(directory, exist_ok=True)
            if fmt == "csv":
                with open(path, "w", newline="", encoding="utf-8-sig") as handle:
                    writer = csv.DictWriter(handle, fieldnames=fields, extrasaction="ignore")
                    writer.writeheader()
                    for row in rows:
                        writer.writerow({key: row.get(key) for key in fields})
            else:
                data = [{key: row.get(key) for key in fields} for row in rows]
                with open(path, "w", encoding="utf-8") as handle:
                    json.dump(data, handle, ensure_ascii=False, indent=2, default=str)
        except OSError as exc:
            log_error("export", f"{label} export failed: {exc}")
            return False, "Could not write the file. Check the path and permissions."
        log_operation("export_data", auth_service.current_actor(), f"{label} records={len(rows)}; format={fmt}")
        return True, f"Exported {len(rows)} {label} record(s) to {path}."

    @staticmethod
    def _read_records(path):
        """Return (records, error_message). records is None on failure."""
        if not _text(path) or not os.path.isfile(path):
            return None, "File not found."
        lower = path.lower()
        try:
            if lower.endswith(".json"):
                with open(path, encoding="utf-8-sig") as handle:
                    data = json.load(handle)
                if not isinstance(data, list):
                    return None, "JSON file must contain a list of records."
                return [dict(item) for item in data if isinstance(item, dict)], ""
            if lower.endswith(".csv"):
                with open(path, newline="", encoding="utf-8-sig") as handle:
                    return list(csv.DictReader(handle)), ""
        except (OSError, ValueError, csv.Error, TypeError) as exc:
            log_error("import", f"read failed: {exc}")
            return None, IMPORT_FAILURE
        return None, "Unsupported file type. Use .json or .csv."

    def import_users(self, path):
        """Import users from JSON/CSV. Passwords may be plain text or 32-char MD5 hashes."""
        records, error = self._read_records(path)
        if records is None:
            return False, error or IMPORT_FAILURE
        imported = 0
        problems = []
        for index, record in enumerate(records, start=1):
            sid = _text(record.get("StudentId"))
            name = _text(record.get("Name"))
            password = _text(record.get("Password"))
            tel = _text(record.get("tel")) or None
            is_admin = _text(record.get("IsAdmin")).lower() in ("1", "true", "yes")
            if not password:
                problems.append(f"record {index} ({sid or '?'}): password missing")
                continue
            if _is_hex_md5(password):
                password_hash = password.lower()
            else:
                ok, msg = validator.validate_password(password)
                if not ok:
                    problems.append(f"record {index} ({sid or '?'}): {msg}")
                    continue
                password_hash = encryptor.md5_hash(password)
            ok, msg = user_service.add_user_record(sid, name, password_hash, tel, is_admin)
            if ok:
                imported += 1
            else:
                problems.append(f"record {index} ({sid or '?'}): {msg}")
        log_operation("import_users", auth_service.current_actor(), f"imported={imported}; skipped={len(problems)}")
        return True, self._summary("user", imported, problems)

    def import_books(self, path):
        """Import books from JSON/CSV."""
        records, error = self._read_records(path)
        if records is None:
            return False, error or IMPORT_FAILURE
        imported = 0
        problems = []
        for index, record in enumerate(records, start=1):
            book_id = _text(record.get("BookId"))
            ok, msg = book_service.add_book(
                _text(record.get("BookName")),
                book_id,
                _text(record.get("Auth")),
                _text(record.get("Category")) or None,
                _text(record.get("Publisher")) or None,
                _text(record.get("PublishTime")) or None,
                _text(record.get("NumStorage")) or "0",
            )
            if ok:
                imported += 1
            else:
                problems.append(f"record {index} ({book_id or '?'}): {msg}")
        log_operation("import_books", auth_service.current_actor(), f"imported={imported}; skipped={len(problems)}")
        return True, self._summary("book", imported, problems)

    @staticmethod
    def _summary(label, imported, problems):
        text = f"Imported {imported} {label} record(s); skipped {len(problems)}."
        if problems:
            text += "\nFirst problems:\n  " + "\n  ".join(problems[:5])
        return text


data_io_service = DataIOService()
