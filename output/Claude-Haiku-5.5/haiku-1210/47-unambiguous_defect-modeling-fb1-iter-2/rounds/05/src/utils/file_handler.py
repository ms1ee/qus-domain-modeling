"""Import and export of user and book data in JSON and CSV formats."""
import csv
import json
import os
import re
from datetime import datetime
from typing import Optional

from config.settings import FILE_PATHS
from services.book_service import book_service
from services.user_service import user_service
from utils.logger import log_error, log_operation

HASH_RE = re.compile(r"[0-9a-fA-F]{32}")


class FileHandler:
    """Exports users (default CSV) and books (default JSON); imports JSON or CSV.

    Passwords are never exported. Failures return None (imports) or False (exports)."""

    USER_EXPORT_FIELDS = ("StudentId", "Name", "IsAdmin", "tel", "CreateTime")
    BOOK_EXPORT_FIELDS = ("BookId", "BookName", "Auth", "Category", "Publisher",
                          "PublishTime", "NumStorage", "NumCanBorrow", "NumBookinged")

    @staticmethod
    def default_path(name: str, extension: str) -> str:
        return os.path.join(FILE_PATHS["export_dir"], f"{name}_{datetime.now():%Y%m%d_%H%M%S}{extension}")

    @staticmethod
    def _extension(path: str) -> str:
        return os.path.splitext(path)[1].lower()

    def _write_rows(self, path: str, rows: list, fields, fmt: str) -> bool:
        try:
            directory = os.path.dirname(os.path.abspath(path))
            os.makedirs(directory, exist_ok=True)
            if fmt == ".json":
                with open(path, "w", encoding="utf-8") as handle:
                    json.dump(rows, handle, ensure_ascii=False, indent=2)
            else:
                with open(path, "w", newline="", encoding="utf-8-sig") as handle:
                    writer = csv.DictWriter(handle, fieldnames=list(fields))
                    writer.writeheader()
                    writer.writerows(rows)
            return True
        except PermissionError as exc:
            log_error("EXPORT", f"permission denied: {exc}")
        except OSError as exc:
            log_error("EXPORT", f"cannot write {path}: {exc}")
        return False

    def _read_rows(self, path: str) -> Optional[list]:
        fmt = self._extension(path)
        try:
            if fmt == ".json":
                with open(path, "r", encoding="utf-8-sig") as handle:
                    data = json.load(handle)
                if isinstance(data, dict):
                    for key in ("users", "books", "records", "data"):
                        if isinstance(data.get(key), list):
                            data = data[key]
                            break
                if not isinstance(data, list) or not all(isinstance(item, dict) for item in data):
                    log_error("IMPORT", f"JSON must contain a list of objects: {path}")
                    return None
                return data
            if fmt == ".csv":
                with open(path, "r", newline="", encoding="utf-8-sig") as handle:
                    return list(csv.DictReader(handle))
            log_error("IMPORT", f"unsupported file format: {path}")
            return None
        except FileNotFoundError:
            log_error("IMPORT", f"file not found: {path}")
        except PermissionError:
            log_error("IMPORT", f"permission denied: {path}")
        except (json.JSONDecodeError, UnicodeDecodeError, csv.Error, ValueError) as exc:
            log_error("IMPORT", f"cannot parse {path}: {exc}")
        except OSError as exc:
            log_error("IMPORT", f"cannot read {path}: {exc}")
        return None

    @staticmethod
    def _normalize(record: dict) -> dict:
        return {re.sub(r"[\s_\-]", "", str(key)).lower(): value for key, value in record.items()}

    @staticmethod
    def _pick(record: dict, *keys) -> str:
        for key in keys:
            value = record.get(key)
            if value is not None and str(value).strip() != "":
                return str(value).strip()
        return ""

    def export_users(self, path: Optional[str] = None) -> bool:
        target = path or self.default_path("users", ".csv")
        fmt = self._extension(target)
        if fmt not in (".csv", ".json"):
            fmt = ".csv"
        rows = [
            {
                "StudentId": user.student_id,
                "Name": user.name,
                "IsAdmin": user.is_admin,
                "tel": user.tel or "",
                "CreateTime": user.create_time or "",
            }
            for user in user_service.get_all_users()
        ]
        ok = self._write_rows(target, rows, self.USER_EXPORT_FIELDS, fmt)
        if ok:
            log_operation("EXPORT_USERS", "admin", f"path={target} count={len(rows)}")
        return ok

    def export_books(self, path: Optional[str] = None) -> bool:
        target = path or self.default_path("books", ".json")
        fmt = self._extension(target)
        if fmt not in (".csv", ".json"):
            fmt = ".json"
        rows = [
            {
                "BookId": book.book_id,
                "BookName": book.book_name,
                "Auth": book.author,
                "Category": book.category or "",
                "Publisher": book.publisher or "",
                "PublishTime": book.publish_time or "",
                "NumStorage": book.num_storage,
                "NumCanBorrow": book.num_can_borrow,
                "NumBookinged": book.num_bookinged,
            }
            for book in book_service.get_all_books()
        ]
        ok = self._write_rows(target, rows, self.BOOK_EXPORT_FIELDS, fmt)
        if ok:
            log_operation("EXPORT_BOOKS", "admin", f"path={target} count={len(rows)}")
        return ok

    def import_books(self, path: str) -> Optional[int]:
        """Import books. Returns the number imported, or None if the file could not be read."""
        records = self._read_rows(path)
        if records is None:
            return None
        imported = 0
        skipped = 0
        for raw in records:
            rec = self._normalize(raw)
            ok, message = book_service.add_book(
                book_name=self._pick(rec, "bookname", "title", "name"),
                book_id=self._pick(rec, "bookid", "isbn", "id"),
                auth=self._pick(rec, "auth", "author"),
                category=self._pick(rec, "category") or None,
                publisher=self._pick(rec, "publisher") or None,
                publish_time=self._pick(rec, "publishtime", "publishdate", "publish") or None,
                num_storage=self._pick(rec, "numstorage", "stock", "quantity") or "0",
            )
            if ok:
                imported += 1
            else:
                skipped += 1
                log_error("IMPORT_BOOK", f"skipped record: {message}")
        log_operation("IMPORT_BOOKS", "admin", f"path={path} imported={imported} skipped={skipped}")
        return imported

    def import_users(self, path: str) -> Optional[int]:
        """Import users. Records without a password are skipped. Returns count or None."""
        records = self._read_rows(path)
        if records is None:
            return None
        imported = 0
        skipped = 0
        for raw in records:
            rec = self._normalize(raw)
            password = self._pick(rec, "password")
            role_text = self._pick(rec, "isadmin", "admin", "role").lower()
            is_admin = 1 if role_text in ("1", "true", "yes", "admin", "administrator") else 0
            if not password:
                skipped += 1
                log_error("IMPORT_USER", "skipped record without password")
                continue
            ok, message = user_service.create_user(
                student_id=self._pick(rec, "studentid", "id", "username"),
                name=self._pick(rec, "name"),
                password=password,
                tel=self._pick(rec, "tel", "contact", "phone", "email") or None,
                is_admin=is_admin,
                password_is_hash=bool(HASH_RE.fullmatch(password)),
            )
            if ok:
                imported += 1
            else:
                skipped += 1
                log_error("IMPORT_USER", f"skipped record: {message}")
        log_operation("IMPORT_USERS", "admin", f"path={path} imported={imported} skipped={skipped}")
        return imported


file_handler = FileHandler()
