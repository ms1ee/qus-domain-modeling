"""Import and export of user and book data in JSON and CSV formats."""
from __future__ import annotations

import csv
import json
import os
from datetime import datetime
from typing import Any

from config.settings import FILE_PATHS, ensure_directories
from services.auth_service import auth_service
from services.book_service import book_service
from services.user_service import user_service
from utils.logger import log_error, log_operation

USER_EXPORT_FIELDS = ["StudentId", "Name", "IsAdmin", "tel", "CreateTime", "UpdateTime"]

_USER_KEYS = {
    "studentid": "student_id",
    "name": "name",
    "password": "password",
    "tel": "tel",
    "contact": "tel",
    "isadmin": "is_admin",
    "admin": "is_admin",
}
_BOOK_KEYS = {
    "bookname": "book_name",
    "title": "book_name",
    "bookid": "book_id",
    "auth": "auth",
    "author": "auth",
    "category": "category",
    "publisher": "publisher",
    "publishtime": "publish_time",
    "numstorage": "num_storage",
    "stock": "num_storage",
    "storage": "num_storage",
}


def _timestamp() -> str:
    return datetime.now().strftime("%Y%m%d_%H%M%S")


def _clean(value: Any) -> str | None:
    text = "" if value is None else str(value).strip()
    return text or None


def _is_true(value: Any) -> bool:
    return str(value).strip().lower() in ("1", "true", "yes", "y")


def _normalise(record: dict, key_map: dict[str, str]) -> dict[str, Any]:
    result: dict[str, Any] = {}
    for key, value in record.items():
        if key is None:
            continue
        mapped = key_map.get(str(key).strip().lower().replace("_", "").replace(" ", ""))
        if mapped:
            result[mapped] = value
    return result


def _read_records(path: str) -> list[dict] | None:
    """Read a JSON list or CSV file. Returns None when the file cannot be used."""
    try:
        extension = os.path.splitext(path)[1].lower()
        if extension == ".json":
            with open(path, encoding="utf-8") as handle:
                data = json.load(handle)
            if not isinstance(data, list):
                raise ValueError("JSON content must be a list of records")
            return [item for item in data if isinstance(item, dict)]
        if extension == ".csv":
            with open(path, newline="", encoding="utf-8-sig") as handle:
                return list(csv.DictReader(handle))
        log_error("import", f"unsupported file type: {path}")
        return None
    except FileNotFoundError:
        log_error("import", f"file not found: {path}")
    except PermissionError:
        log_error("import", f"permission denied: {path}")
    except (json.JSONDecodeError, UnicodeDecodeError, csv.Error, ValueError, OSError) as exc:
        log_error("import", f"cannot parse {path}: {exc}")
    return None


class DataService:
    """Exports and imports user and book data."""

    def export_users_csv(self, path: str | None = None) -> str | None:
        try:
            ensure_directories()
            target = path or os.path.join(FILE_PATHS["export_dir"], f"users_{_timestamp()}.csv")
            users = user_service.get_all_users()
            with open(target, "w", newline="", encoding="utf-8") as handle:
                writer = csv.DictWriter(handle, fieldnames=USER_EXPORT_FIELDS)
                writer.writeheader()
                for user in users:
                    writer.writerow(user.to_record())
        except OSError as exc:
            log_error("export_users", str(exc))
            return None
        log_operation("EXPORT_USERS", auth_service.operator_id(), f"{len(users)} users -> {target}")
        return target

    def export_books_json(self, path: str | None = None) -> str | None:
        try:
            ensure_directories()
            target = path or os.path.join(FILE_PATHS["export_dir"], f"books_{_timestamp()}.json")
            books = book_service.get_all_books()
            with open(target, "w", encoding="utf-8") as handle:
                json.dump([book.to_record() for book in books], handle, ensure_ascii=False, indent=2)
        except OSError as exc:
            log_error("export_books", str(exc))
            return None
        log_operation("EXPORT_BOOKS", auth_service.operator_id(), f"{len(books)} books -> {target}")
        return target

    def import_users(self, path: str) -> tuple[bool, str]:
        records = _read_records(path or "")
        if records is None:
            return False, "Unable to read the file. Check that it exists, is readable and is a valid JSON or CSV file."
        created = skipped = failed = 0
        for raw in records:
            rec = _normalise(raw, _USER_KEYS)
            sid = _clean(rec.get("student_id")) or ""
            if sid and user_service.get_user_by_id(sid) is not None:
                skipped += 1
                continue
            ok, _ = user_service.register_user(sid, str(rec.get("name") or ""),
                                               str(rec.get("password") or ""), _clean(rec.get("tel")))
            if not ok:
                failed += 1
                continue
            created += 1
            if _is_true(rec.get("is_admin")):
                user_service.set_user_role(sid, True)
        log_operation("IMPORT_USERS", auth_service.operator_id(), f"{path}: {created} created")
        return True, f"Import finished: {created} created, {skipped} skipped (already exist), {failed} failed."

    def import_books(self, path: str) -> tuple[bool, str]:
        records = _read_records(path or "")
        if records is None:
            return False, "Unable to read the file. Check that it exists, is readable and is a valid JSON or CSV file."
        created = skipped = failed = 0
        for raw in records:
            rec = _normalise(raw, _BOOK_KEYS)
            bid = _clean(rec.get("book_id")) or ""
            if bid and book_service.get_book_by_id(bid) is not None:
                skipped += 1
                continue
            ok, _ = book_service.add_book(
                book_name=str(rec.get("book_name") or ""),
                book_id=bid,
                auth=str(rec.get("auth") or ""),
                category=_clean(rec.get("category")),
                publisher=_clean(rec.get("publisher")),
                publish_time=_clean(rec.get("publish_time")),
                num_storage=_clean(rec.get("num_storage")) or 0,
            )
            if ok:
                created += 1
            else:
                failed += 1
        log_operation("IMPORT_BOOKS", auth_service.operator_id(), f"{path}: {created} created")
        return True, f"Import finished: {created} created, {skipped} skipped (already exist), {failed} failed."


data_service = DataService()
