"""Import and export of user and book data in JSON and CSV formats."""
import csv
import json
import os
from datetime import datetime
from typing import Optional

from config import settings
from services.book_service import BookService
from services.user_service import UserService
from utils.database import db_manager, DatabaseError
from utils.logger import log_error, log_operation


class DataIOService:
    """Exports users to CSV (without password hashes) and books to JSON; imports JSON or CSV files."""

    USER_EXPORT_FIELDS = ["StudentId", "Name", "IsAdmin", "tel", "CreateTime"]

    def __init__(self, export_dir=None, db=None, user_service=None, book_service=None):
        self.export_dir = export_dir or settings.FILE_PATHS["export_dir"]
        self._db = db or db_manager
        self._users = user_service or UserService(self._db)
        self._books = book_service or BookService(self._db)

    def _default_path(self, name: str, ext: str) -> str:
        os.makedirs(self.export_dir, exist_ok=True)
        return os.path.join(self.export_dir, f"{name}_{datetime.now():%Y%m%d_%H%M%S}.{ext}")

    def export_users_csv(self, file_path=None) -> Optional[str]:
        """Export user data as CSV. Password hashes are intentionally excluded. Returns the path or None."""
        try:
            rows = self._db.execute_query(
                "SELECT StudentId, Name, IsAdmin, tel, CreateTime FROM user ORDER BY StudentId"
            )
            path = file_path or self._default_path("users", "csv")
            with open(path, "w", newline="", encoding="utf-8-sig") as handle:
                writer = csv.DictWriter(handle, fieldnames=self.USER_EXPORT_FIELDS)
                writer.writeheader()
                writer.writerows(rows)
            log_operation("EXPORT", None, f"users csv -> {path}")
            return path
        except (OSError, DatabaseError) as exc:
            log_error("export_users_csv", str(exc))
            return None

    def export_books_json(self, file_path=None) -> Optional[str]:
        """Export book data as JSON. Returns the path or None."""
        try:
            rows = self._db.execute_query("SELECT * FROM book ORDER BY BookId")
            path = file_path or self._default_path("books", "json")
            with open(path, "w", encoding="utf-8") as handle:
                json.dump(rows, handle, indent=2, ensure_ascii=False, default=str)
            log_operation("EXPORT", None, f"books json -> {path}")
            return path
        except (OSError, DatabaseError, TypeError, ValueError) as exc:
            log_error("export_books_json", str(exc))
            return None

    @staticmethod
    def _read_json(path: str) -> list:
        with open(path, "r", encoding="utf-8") as handle:
            data = json.load(handle)
        if isinstance(data, dict):
            return list(data.get("users", []) or []) + list(data.get("books", []) or [])
        if isinstance(data, list):
            return data
        raise ValueError("JSON must contain a list of records.")

    @staticmethod
    def _read_csv(path: str) -> list:
        with open(path, "r", encoding="utf-8-sig", newline="") as handle:
            return [dict(row) for row in csv.DictReader(handle)]

    @staticmethod
    def _pick(normalized: dict, *names):
        for name in names:
            key = name.lower().replace("_", "")
            value = normalized.get(key)
            if value is not None and str(value).strip() != "":
                return str(value).strip()
        return None

    def _import_record(self, record) -> tuple:
        if not isinstance(record, dict):
            return False, "record is not an object"
        normalized = {str(k).strip().lower().replace("_", ""): v for k, v in record.items()}
        pick = lambda *names: self._pick(normalized, *names)  # noqa: E731
        if pick("studentid") is not None:
            is_admin = (pick("isadmin") or "0").lower() in ("1", "true", "yes")
            ok, message = self._users.register_user(
                pick("studentid"), pick("name"), pick("password"), pick("tel", "contact")
            )
            if ok and is_admin:
                self._users.set_user_role(pick("studentid"), True)
            return ok, message
        if pick("bookid") is not None:
            return self._books.add_book(
                pick("bookname", "title"),
                pick("bookid"),
                pick("auth", "author"),
                pick("category"),
                pick("publisher"),
                pick("publishtime"),
                pick("numstorage", "stock") or "0",
            )
        return False, "unrecognized record (needs StudentId or BookId)"

    def import_file(self, file_path) -> tuple:
        """Import users or books from a JSON or CSV file. Returns (success, summary)."""
        path = (file_path or "").strip().strip('"').strip("'")
        try:
            if not os.path.isfile(path):
                raise FileNotFoundError(path)
            ext = os.path.splitext(path)[1].lower()
            if ext == ".json":
                records = self._read_json(path)
            elif ext == ".csv":
                records = self._read_csv(path)
            else:
                return False, "Unsupported file type. Please use a .json or .csv file."
        except FileNotFoundError:
            log_error("import_file", f"file not found: {path}")
            return False, "File not found."
        except PermissionError:
            log_error("import_file", f"permission denied: {path}")
            return False, "Permission denied when reading the file."
        except (ValueError, UnicodeDecodeError, csv.Error) as exc:
            log_error("import_file", str(exc))
            return False, f"Invalid file content: {exc}"
        except OSError as exc:
            log_error("import_file", str(exc))
            return False, f"File error: {exc}"

        added, skipped, issues = 0, 0, []
        for record in records:
            ok, message = self._import_record(record)
            if ok:
                added += 1
            else:
                skipped += 1
                if len(issues) < 3:
                    issues.append(message)
        log_operation("IMPORT", None, f"{path}: added={added} skipped={skipped}")
        summary = f"Import finished: {added} added, {skipped} skipped."
        if issues:
            summary += " Issues: " + "; ".join(issues)
        return (added > 0, summary) if records else (False, "The file contains no records.")


data_io_service = DataIOService()
