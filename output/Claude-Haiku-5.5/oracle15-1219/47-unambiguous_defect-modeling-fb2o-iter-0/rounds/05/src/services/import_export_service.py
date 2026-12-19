"""Data import and export in JSON and CSV formats."""
import csv
import json
import os
import re
from datetime import datetime

from config.settings import FILE_PATHS
from services.book_service import book_service
from services.user_service import user_service
from utils.database import db_manager
from utils.encrypt import encryptor
from utils.logger import log_error, log_operation
from utils.validators import validator

HASH_RE = re.compile(r"^[0-9a-fA-F]{32}$")
USER_EXPORT_COLUMNS = ["StudentId", "Name", "Password", "IsAdmin", "tel", "CreateTime"]


def _target_path(prefix, extension, path):
    if path:
        return path
    stamp = datetime.now().strftime("%Y%m%d_%H%M%S")
    return os.path.join(FILE_PATHS["export_dir"], f"{prefix}_{stamp}.{extension}")


def _first(record, *keys):
    for key in keys:
        value = record.get(key)
        if value is not None and str(value).strip() != "":
            return value
    return None


def _to_int(value, default=0):
    try:
        return int(value)
    except (TypeError, ValueError):
        return default


class ImportExportService:
    """Exports user and book data; imports user and book records from JSON or CSV files."""

    def export_users_csv(self, path=None):
        """Export user data (password hashes included, never plaintext) as CSV. Returns the path or None."""
        try:
            rows = db_manager.execute_query(
                "SELECT StudentId, Name, Password, IsAdmin, tel, CreateTime FROM user ORDER BY StudentId"
            )
            target = _target_path("users", "csv", path)
            os.makedirs(os.path.dirname(os.path.abspath(target)), exist_ok=True)
            with open(target, "w", newline="", encoding="utf-8") as handle:
                writer = csv.DictWriter(handle, fieldnames=USER_EXPORT_COLUMNS)
                writer.writeheader()
                for row in rows:
                    writer.writerow({column: row.get(column) for column in USER_EXPORT_COLUMNS})
            log_operation("export_users", "admin", f"file={target} count={len(rows)}")
            return target
        except (OSError, csv.Error) as exc:
            log_error("export_users_csv", str(exc))
            return None

    def export_books_json(self, path=None):
        """Export book data as JSON. Returns the path or None."""
        try:
            rows = db_manager.execute_query("SELECT * FROM book ORDER BY BookId")
            data = [
                {
                    "bookId": row["BookId"],
                    "bookName": row["BookName"],
                    "author": row["Auth"],
                    "category": row["Category"],
                    "publisher": row["Publisher"],
                    "publishTime": row["PublishTime"],
                    "numStorage": row["NumStorage"],
                    "numCanBorrow": row["NumCanBorrow"],
                    "numBookinged": row["NumBookinged"],
                }
                for row in rows
            ]
            target = _target_path("books", "json", path)
            os.makedirs(os.path.dirname(os.path.abspath(target)), exist_ok=True)
            with open(target, "w", encoding="utf-8") as handle:
                json.dump(data, handle, ensure_ascii=False, indent=2)
            log_operation("export_books", "admin", f"file={target} count={len(data)}")
            return target
        except (OSError, TypeError, ValueError) as exc:
            log_error("export_books_json", str(exc))
            return None

    @staticmethod
    def _normalize(record):
        return {
            str(key).strip().lower().replace("_", ""): (value.strip() if isinstance(value, str) else value)
            for key, value in record.items()
            if key is not None
        }

    def _load_records(self, path):
        """Read JSON (list of objects, or object containing a list) or CSV records. Returns None on failure."""
        try:
            if not path or not os.path.isfile(path):
                raise FileNotFoundError(f"File not found: {path}")
            extension = os.path.splitext(path)[1].lower()
            with open(path, "r", encoding="utf-8-sig", newline="") as handle:
                if extension == ".json":
                    payload = json.load(handle)
                    if isinstance(payload, dict):
                        lists = [value for value in payload.values() if isinstance(value, list)]
                        payload = lists[0] if lists else []
                    if not isinstance(payload, list):
                        raise ValueError("JSON content must be a list of records.")
                    records = payload
                elif extension == ".csv":
                    records = list(csv.DictReader(handle))
                else:
                    raise ValueError("Unsupported file type. Use a .json or .csv file.")
            return [self._normalize(record) for record in records if isinstance(record, dict)]
        except (OSError, ValueError, csv.Error, UnicodeDecodeError) as exc:
            log_error("import_records", str(exc))
            return None

    def import_users(self, path):
        """Import users from JSON/CSV. Plaintext passwords are hashed; 32-char MD5 hashes are kept."""
        records = self._load_records(path)
        if records is None:
            return False, f"Could not read '{path}'. Check that the file exists and is valid JSON or CSV."
        imported = 0
        skipped = []
        for record in records:
            sid = str(_first(record, "studentid") or "").strip()
            name = str(_first(record, "name") or "").strip()
            password = _first(record, "password")
            if password is None:
                skipped.append(f"{sid or '?'}: missing password")
                continue
            password = str(password)
            if not HASH_RE.match(password):
                ok, err = validator.validate_password(password)
                if not ok:
                    skipped.append(f"{sid or '?'}: {err}")
                    continue
                password_hash = encryptor.md5_hash(password)
            else:
                password_hash = password
            tel = _first(record, "tel")
            ok, message = user_service.add_user_record(
                sid, name, password_hash, _to_int(_first(record, "isadmin"), 0), str(tel) if tel is not None else None
            )
            if ok:
                imported += 1
            else:
                skipped.append(f"{sid or '?'}: {message}")
        log_operation("import_users", "admin", f"file={path} imported={imported} skipped={len(skipped)}")
        return True, self._summary("users", imported, skipped)

    def import_books(self, path):
        """Import books from JSON/CSV using the same rules as manual book addition."""
        records = self._load_records(path)
        if records is None:
            return False, f"Could not read '{path}'. Check that the file exists and is valid JSON or CSV."
        imported = 0
        skipped = []
        for record in records:
            book_id = str(_first(record, "bookid") or "").strip()
            ok, message = book_service.add_book(
                str(_first(record, "bookname") or ""),
                book_id,
                str(_first(record, "author", "auth") or ""),
                _first(record, "category"),
                _first(record, "publisher"),
                _first(record, "publishtime"),
                _first(record, "numstorage", "stock") or 0,
            )
            if ok:
                imported += 1
            else:
                skipped.append(f"{book_id or '?'}: {message}")
        log_operation("import_books", "admin", f"file={path} imported={imported} skipped={len(skipped)}")
        return True, self._summary("books", imported, skipped)

    @staticmethod
    def _summary(kind, imported, skipped):
        text = f"Import of {kind} finished: {imported} imported, {len(skipped)} skipped."
        if skipped:
            preview = "; ".join(skipped[:5])
            text += f"\n  Skipped details (first 5): {preview}"
        return text


import_export_service = ImportExportService()
