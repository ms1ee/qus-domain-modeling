"""Import and export of user and book data in JSON and CSV formats."""

import csv
import json
import os
import re
from typing import List, Optional, Tuple

from config.settings import FILE_PATHS
from services.book_service import book_service
from services.common import actor_id
from services.user_service import HASH_RE, user_service
from utils.database import db_manager
from utils.logger import log_error, log_operation

USER_FIELDS = ["StudentId", "Name", "IsAdmin", "tel", "Password"]


def _default_path(name: str, extension: str) -> str:
    os.makedirs(FILE_PATHS["export"], exist_ok=True)
    from datetime import datetime
    stamp = datetime.now().strftime("%Y%m%d_%H%M%S")
    return os.path.join(FILE_PATHS["export"], f"{name}_{stamp}.{extension}")


def _ensure_parent(path: str) -> None:
    parent = os.path.dirname(os.path.abspath(path))
    os.makedirs(parent, exist_ok=True)


def _os_error_message(exc: OSError) -> str:
    if isinstance(exc, FileNotFoundError):
        return "File or directory not found."
    if isinstance(exc, PermissionError):
        return "Permission denied."
    return "File operation failed. Please check the path."


def _load_records(path: Optional[str]) -> Tuple[Optional[List[dict]], str]:
    """Load records from a JSON or CSV file. Returns (records, error_message)."""
    if not path:
        return None, "No file path was given."
    if not os.path.isfile(path):
        return None, f"File not found: {path}"
    extension = os.path.splitext(path)[1].lower()
    try:
        if extension == ".json":
            with open(path, "r", encoding="utf-8") as handle:
                data = json.load(handle)
            if isinstance(data, dict):
                for key in ("users", "books", "records", "data"):
                    if isinstance(data.get(key), list):
                        data = data[key]
                        break
                else:
                    return None, "JSON must contain a list of records."
            if not isinstance(data, list):
                return None, "JSON must contain a list of records."
            return [item for item in data if isinstance(item, dict)], ""
        if extension == ".csv":
            with open(path, "r", newline="", encoding="utf-8-sig") as handle:
                return list(csv.DictReader(handle)), ""
        return None, "Unsupported file type. Use .json or .csv."
    except (json.JSONDecodeError, UnicodeDecodeError) as exc:
        log_error("IMPORT", str(exc))
        return None, f"Invalid file content: {exc}"
    except OSError as exc:
        log_error("IMPORT", str(exc))
        return None, _os_error_message(exc)


def _normalise(record: dict) -> dict:
    """Make keys lowercase and strip non-letters, so 'Student ID' and 'StudentId' match."""
    return {re.sub(r"[^a-z]", "", str(key).lower()): value for key, value in record.items()}


def _pick(record: dict, *keys: str) -> str:
    for key in keys:
        value = record.get(key)
        if value is not None and str(value).strip() != "":
            return str(value).strip()
    return ""


def _to_flag(value: str) -> bool:
    return str(value).strip().lower() in ("1", "true", "yes", "y", "admin")


def _summary(label: str, imported: int, failures: List[str], total: int) -> Tuple[bool, str]:
    message = f"Imported {imported} of {total} {label} record(s)."
    if failures:
        shown = "; ".join(failures[:5])
        message += f" Skipped {len(failures)}: {shown}" + (" ..." if len(failures) > 5 else "")
    log_operation("IMPORT", actor_id(), message)
    return True, message


class DataIOService:
    """Exports user data as CSV and book data as JSON; imports both formats."""

    def export_users_csv(self, path: Optional[str] = None) -> Tuple[bool, str]:
        try:
            target = path or _default_path("users", "csv")
            _ensure_parent(target)
            users = user_service.get_all_users()
            with open(target, "w", newline="", encoding="utf-8") as handle:
                writer = csv.DictWriter(handle, fieldnames=USER_FIELDS)
                writer.writeheader()
                for user in users:
                    writer.writerow({
                        "StudentId": user["StudentId"],
                        "Name": user["Name"],
                        "IsAdmin": int(user.get("IsAdmin") or 0),
                        "tel": user.get("tel") or "",
                        "Password": user.get("Password") or "",
                    })
        except OSError as exc:
            log_error("EXPORT_USERS", str(exc))
            return False, _os_error_message(exc)
        log_operation("EXPORT", actor_id(), f"Exported {len(users)} users to {target}")
        return True, f"Exported {len(users)} user(s) to {target}. Passwords are exported as MD5 hashes."

    def export_books_json(self, path: Optional[str] = None) -> Tuple[bool, str]:
        try:
            target = path or _default_path("books", "json")
            _ensure_parent(target)
            books = book_service.get_all_books()
            payload = [
                {
                    "BookName": book["BookName"],
                    "BookId": book["BookId"],
                    "Auth": book["Auth"],
                    "Category": book["Category"],
                    "Publisher": book["Publisher"],
                    "PublishTime": book["PublishTime"],
                    "NumStorage": book["NumStorage"],
                    "NumCanBorrow": book["NumCanBorrow"],
                    "NumBookinged": book["NumBookinged"],
                }
                for book in books
            ]
            with open(target, "w", encoding="utf-8") as handle:
                json.dump(payload, handle, ensure_ascii=False, indent=2)
        except OSError as exc:
            log_error("EXPORT_BOOKS", str(exc))
            return False, _os_error_message(exc)
        log_operation("EXPORT", actor_id(), f"Exported {len(books)} books to {target}")
        return True, f"Exported {len(books)} book(s) to {target}."

    def import_users(self, path: Optional[str]) -> Tuple[bool, str]:
        records, error = _load_records(path)
        if error:
            return False, error
        imported, failures = 0, []
        for index, raw in enumerate(records, start=1):
            rec = _normalise(raw)
            password = _pick(rec, "password")
            ok, message = user_service.import_user(
                student_id=_pick(rec, "studentid"),
                name=_pick(rec, "name"),
                password=password,
                tel=_pick(rec, "tel", "contact") or None,
                is_admin=_to_flag(_pick(rec, "isadmin")),
                password_is_hash=bool(HASH_RE.match(password.lower())) if password else False,
            )
            if ok:
                imported += 1
            else:
                failures.append(f"record {index}: {message}")
        return _summary("user", imported, failures, len(records))

    def import_books(self, path: Optional[str]) -> Tuple[bool, str]:
        records, error = _load_records(path)
        if error:
            return False, error
        imported, failures = 0, []
        for index, raw in enumerate(records, start=1):
            rec = _normalise(raw)
            ok, message = book_service.add_book(
                book_name=_pick(rec, "bookname", "title"),
                book_id=_pick(rec, "bookid", "isbn", "id"),
                auth=_pick(rec, "auth", "author"),
                category=_pick(rec, "category") or None,
                publisher=_pick(rec, "publisher") or None,
                publish_time=_pick(rec, "publishtime", "publishdate", "publicationtime") or None,
                num_storage=_pick(rec, "numstorage", "stock", "quantity") or 0,
            )
            if ok:
                imported += 1
            else:
                failures.append(f"record {index}: {message}")
        return _summary("book", imported, failures, len(records))


data_io_service = DataIOService()
