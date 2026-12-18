"""Batch import and export of user and book data in JSON and CSV formats."""

import csv
import json
import os
import re
from datetime import datetime

from config.settings import FILE_PATHS
from services.auth_service import auth_service
from services.book_service import book_service
from services.user_service import user_service
from utils.logger import log_error, log_operation

USER_EXPORT_HEADERS = ["StudentId", "Name", "IsAdmin", "tel", "CreateTime", "UpdateTime"]
BOOK_EXPORT_KEYS = ["BookName", "BookId", "Auth", "Category", "Publisher",
                    "PublishTime", "NumStorage", "NumCanBorrow", "NumBookinged"]

USER_ALIASES = {
    "studentid": "student_id", "name": "name", "password": "password", "tel": "tel",
    "contact": "tel", "phone": "tel", "email": "tel", "isadmin": "is_admin", "admin": "is_admin",
}
BOOK_ALIASES = {
    "bookname": "book_name", "title": "book_name", "bookid": "book_id", "id": "book_id",
    "isbn": "book_id", "auth": "author", "author": "author", "category": "category",
    "publisher": "publisher", "publishtime": "publish_time", "publishdate": "publish_time",
    "numstorage": "num_storage", "stock": "num_storage", "quantity": "num_storage",
}


def _normalize(record: dict, aliases: dict) -> dict:
    result = {}
    for key, value in record.items():
        if key is None:
            continue
        canonical = aliases.get(re.sub(r"[^a-z]", "", str(key).lower()))
        if canonical and canonical not in result:
            result[canonical] = "" if value is None else str(value).strip()
    return result


def _is_truthy(value) -> bool:
    return str(value).strip().lower() in ("1", "true", "yes", "y", "admin")


class ImportExportService:
    """Reads and writes data files. File errors return None/False instead of crashing."""

    def _output_path(self, prefix: str, extension: str) -> str:
        os.makedirs(FILE_PATHS["export_dir"], exist_ok=True)
        return os.path.join(FILE_PATHS["export_dir"],
                            f"{prefix}_{datetime.now().strftime('%Y%m%d_%H%M%S')}.{extension}")

    def _read_records(self, path: str) -> list[dict] | None:
        extension = os.path.splitext(str(path))[1].lower()
        try:
            if extension == ".json":
                with open(path, encoding="utf-8") as handle:
                    data = json.load(handle)
                if isinstance(data, dict):
                    lists = [value for value in data.values() if isinstance(value, list)]
                    data = lists[0] if lists else []
                if not isinstance(data, list):
                    return None
                return [item for item in data if isinstance(item, dict)]
            if extension == ".csv":
                with open(path, encoding="utf-8-sig", newline="") as handle:
                    return list(csv.DictReader(handle))
            log_error("IMPORT", f"Unsupported file type: {path}")
            return None
        except FileNotFoundError:
            log_error("IMPORT", f"File not found: {path}")
        except PermissionError:
            log_error("IMPORT", f"Permission denied: {path}")
        except (json.JSONDecodeError, csv.Error, UnicodeDecodeError, OSError) as exc:
            log_error("IMPORT", f"Cannot parse {path}: {exc}")
        return None

    def export_users_csv(self, path: str | None = None) -> str | None:
        """Export users to CSV. Password hashes are intentionally excluded."""
        users = user_service.get_all_users()
        target = path or self._output_path("users_export", "csv")
        try:
            os.makedirs(os.path.dirname(os.path.abspath(target)), exist_ok=True)
            with open(target, "w", encoding="utf-8", newline="") as handle:
                writer = csv.writer(handle)
                writer.writerow(USER_EXPORT_HEADERS)
                for user in users:
                    writer.writerow([user.studentId, user.name, user.isAdmin, user.tel or "",
                                     user.createTime or "", user.updateTime or ""])
        except (OSError, csv.Error) as exc:
            log_error("EXPORT_USERS", str(exc))
            return None
        log_operation("EXPORT_USERS", auth_service.current_actor(), f"file={target}, records={len(users)}")
        return target

    def export_books_json(self, path: str | None = None) -> str | None:
        books = book_service.get_all_books()
        target = path or self._output_path("books_export", "json")
        payload = [
            {key: getattr(book, attr) for key, attr in zip(
                BOOK_EXPORT_KEYS,
                ["bookName", "bookId", "author", "category", "publisher",
                 "publishTime", "numStorage", "numCanBorrow", "numBookinged"])}
            for book in books
        ]
        try:
            os.makedirs(os.path.dirname(os.path.abspath(target)), exist_ok=True)
            with open(target, "w", encoding="utf-8") as handle:
                json.dump(payload, handle, indent=2, ensure_ascii=False)
        except OSError as exc:
            log_error("EXPORT_BOOKS", str(exc))
            return None
        log_operation("EXPORT_BOOKS", auth_service.current_actor(), f"file={target}, records={len(payload)}")
        return target

    def import_users(self, path: str) -> tuple[bool, str]:
        records = self._read_records(path)
        if records is None:
            return False, "Could not read the file. Check the path, permissions and that the format is JSON or CSV."
        imported = skipped = failed = 0
        for raw in records:
            row = _normalize(raw, USER_ALIASES)
            sid = row.get("student_id", "")
            if not sid:
                failed += 1
                continue
            if user_service.get_user_by_id(sid) is not None:
                skipped += 1
                continue
            ok, _ = user_service.register_user(sid, row.get("name", ""), row.get("password", ""),
                                               row.get("tel") or None)
            if not ok:
                failed += 1
                continue
            imported += 1
            if _is_truthy(row.get("is_admin", "")):
                user_service.set_permission(sid, True)
        log_operation("IMPORT_USERS", auth_service.current_actor(),
                      f"file={path}, imported={imported}, skipped={skipped}, failed={failed}")
        return True, f"Import finished: {imported} imported, {skipped} skipped (already exist), {failed} failed."

    def import_books(self, path: str) -> tuple[bool, str]:
        records = self._read_records(path)
        if records is None:
            return False, "Could not read the file. Check the path, permissions and that the format is JSON or CSV."
        imported = skipped = failed = 0
        for raw in records:
            row = _normalize(raw, BOOK_ALIASES)
            bid = row.get("book_id", "")
            if not bid:
                failed += 1
                continue
            if book_service.get_book_by_id(bid) is not None:
                skipped += 1
                continue
            ok, _ = book_service.add_book(
                row.get("book_name", ""), bid, row.get("author", ""),
                row.get("category") or None, row.get("publisher") or None,
                row.get("publish_time") or None, row.get("num_storage") or 0,
            )
            if ok:
                imported += 1
            else:
                failed += 1
        log_operation("IMPORT_BOOKS", auth_service.current_actor(),
                      f"file={path}, imported={imported}, skipped={skipped}, failed={failed}")
        return True, f"Import finished: {imported} imported, {skipped} skipped (already exist), {failed} failed."


import_export_service = ImportExportService()
