"""Batch import and export of users and books (JSON and CSV)."""
import csv
import json
import os
import re

from services.auth_service import auth_service
from services.book_service import book_service
from services.user_service import user_service
from utils.logger import log_error, log_operation

USER_EXPORT_HEADERS = ["StudentId", "Name", "IsAdmin", "tel", "CreateTime"]
BOOK_EXPORT_HEADERS = ["BookName", "BookId", "Auth", "Category", "Publisher",
                       "PublishTime", "NumStorage", "NumCanBorrow", "NumBookinged"]

USER_ALIASES = {
    "studentid": "student_id", "name": "name", "password": "password",
    "tel": "tel", "contact": "tel", "isadmin": "is_admin", "admin": "is_admin",
}
BOOK_ALIASES = {
    "bookname": "title", "title": "title", "bookid": "book_id",
    "auth": "author", "author": "author", "category": "category",
    "publisher": "publisher", "publishtime": "publish_time",
    "publicationtime": "publish_time", "numstorage": "stock",
    "stock": "stock", "stockquantity": "stock",
}


def _canonical(record: dict, aliases: dict) -> dict:
    """Map flexible column names (case/underscore-insensitive) to canonical keys."""
    result = {}
    for key, value in record.items():
        if key is None:
            continue
        normalized = re.sub(r"[^a-z]", "", str(key).lower())
        if normalized in aliases:
            result[aliases[normalized]] = "" if value is None else str(value).strip()
    return result


def _truthy(value) -> bool:
    return str(value).strip().lower() in ("1", "true", "yes", "y")


def _load_records(path: str) -> list[dict]:
    ext = os.path.splitext(path)[1].lower()
    if ext == ".json":
        with open(path, encoding="utf-8-sig") as handle:
            data = json.load(handle)
        if isinstance(data, dict):
            for key in ("users", "books", "records", "data"):
                if isinstance(data.get(key), list):
                    data = data[key]
                    break
        if not isinstance(data, list):
            raise ValueError("JSON file must contain a list of records.")
        return [dict(item) for item in data if isinstance(item, dict)]
    if ext == ".csv":
        with open(path, newline="", encoding="utf-8-sig") as handle:
            return list(csv.DictReader(handle))
    raise ValueError("Unsupported file format. Use a .json or .csv file.")


def _ensure_parent(path: str) -> None:
    os.makedirs(os.path.dirname(os.path.abspath(path)), exist_ok=True)


def _file_error(exc: Exception, path: str) -> str:
    if isinstance(exc, FileNotFoundError):
        return f"File not found: {path}"
    if isinstance(exc, PermissionError):
        return f"Permission denied: {path}"
    if isinstance(exc, ValueError):
        return f"Invalid file content: {exc}"
    return f"File operation failed: {exc}"


class ImportExportService:
    @staticmethod
    def _book_records() -> list[dict]:
        return [
            {
                "BookName": b.title, "BookId": b.book_id, "Auth": b.author,
                "Category": b.category or "", "Publisher": b.publisher or "",
                "PublishTime": b.publish_time or "", "NumStorage": b.stock_quantity,
                "NumCanBorrow": b.available_quantity, "NumBookinged": b.reserved_quantity,
            }
            for b in book_service.get_all_books()
        ]

    def export_users_csv(self, path: str) -> tuple[bool, str]:
        """Export user data (password hashes are intentionally excluded)."""
        try:
            users = user_service.get_all_users()
            _ensure_parent(path)
            with open(path, "w", newline="", encoding="utf-8-sig") as handle:
                writer = csv.writer(handle)
                writer.writerow(USER_EXPORT_HEADERS)
                for user in users:
                    writer.writerow([user.student_id, user.name, user.is_admin,
                                     user.tel or "", user.create_time or ""])
        except OSError as exc:
            log_error("EXPORT_USERS", str(exc))
            return False, _file_error(exc, path)
        log_operation("EXPORT_USERS", auth_service.current_student_id(), f"{len(users)} users -> {path}")
        return True, f"Exported {len(users)} users to {path}."

    def export_books_json(self, path: str) -> tuple[bool, str]:
        try:
            records = self._book_records()
            _ensure_parent(path)
            with open(path, "w", encoding="utf-8") as handle:
                json.dump(records, handle, ensure_ascii=False, indent=2)
        except OSError as exc:
            log_error("EXPORT_BOOKS", str(exc))
            return False, _file_error(exc, path)
        log_operation("EXPORT_BOOKS", auth_service.current_student_id(), f"{len(records)} books -> {path}")
        return True, f"Exported {len(records)} books to {path}."

    def export_books_csv(self, path: str) -> tuple[bool, str]:
        try:
            records = self._book_records()
            _ensure_parent(path)
            with open(path, "w", newline="", encoding="utf-8-sig") as handle:
                writer = csv.DictWriter(handle, fieldnames=BOOK_EXPORT_HEADERS)
                writer.writeheader()
                writer.writerows(records)
        except OSError as exc:
            log_error("EXPORT_BOOKS", str(exc))
            return False, _file_error(exc, path)
        log_operation("EXPORT_BOOKS", auth_service.current_student_id(), f"{len(records)} books -> {path}")
        return True, f"Exported {len(records)} books to {path}."

    def import_books(self, path: str) -> tuple[bool, str]:
        try:
            records = _load_records(path)
        except (OSError, ValueError) as exc:
            log_error("IMPORT_BOOKS", str(exc))
            return False, _file_error(exc, path)
        imported = 0
        errors: list[str] = []
        for number, raw in enumerate(records, start=1):
            data = _canonical(raw, BOOK_ALIASES)
            ok, message = book_service.add_book(
                data.get("title", ""), data.get("book_id", ""), data.get("author", ""),
                data.get("category") or None, data.get("publisher") or None,
                data.get("publish_time") or None, data.get("stock") or 0,
            )
            if ok:
                imported += 1
            else:
                errors.append(f"Record {number}: {message}")
        log_operation("IMPORT_BOOKS", auth_service.current_student_id(),
                      f"{imported} imported, {len(errors)} skipped from {path}")
        return True, self._summary("books", imported, errors)

    def import_users(self, path: str) -> tuple[bool, str]:
        try:
            records = _load_records(path)
        except (OSError, ValueError) as exc:
            log_error("IMPORT_USERS", str(exc))
            return False, _file_error(exc, path)
        operator = auth_service.current_student_id()
        imported = 0
        errors: list[str] = []
        for number, raw in enumerate(records, start=1):
            data = _canonical(raw, USER_ALIASES)
            ok, message = user_service.create_user_by_admin(
                data.get("student_id", ""), data.get("name", ""), data.get("password", ""),
                data.get("tel") or None, _truthy(data.get("is_admin", "")), operator,
            )
            if ok:
                imported += 1
            else:
                errors.append(f"Record {number}: {message}")
        log_operation("IMPORT_USERS", operator, f"{imported} imported, {len(errors)} skipped from {path}")
        return True, self._summary("users", imported, errors)

    @staticmethod
    def _summary(kind: str, imported: int, errors: list[str]) -> str:
        text = f"Import finished: {imported} {kind} imported, {len(errors)} skipped."
        if errors:
            text += "\n  " + "\n  ".join(errors[:5])
            if len(errors) > 5:
                text += f"\n  ... and {len(errors) - 5} more."
        return text


import_export_service = ImportExportService()
