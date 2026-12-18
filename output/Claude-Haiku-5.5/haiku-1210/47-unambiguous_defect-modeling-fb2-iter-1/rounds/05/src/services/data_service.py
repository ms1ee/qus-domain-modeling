"""Import and export of user and book data in CSV and JSON formats."""
import csv
import datetime as dt
import json
import os
import re

from config.settings import FILE_PATHS, ensure_directories
from services.auth_service import auth_service
from services.book_service import book_service
from services.user_service import user_service
from utils.encrypt import encryptor
from utils.logger import log_error, log_operation
from utils.validators import first_error, validator

_HASH_RE = re.compile(r"[0-9a-fA-F]{32}")
USER_EXPORT_FIELDS = ["StudentId", "Name", "IsAdmin", "tel", "CreateTime", "UpdateTime"]
BOOK_EXPORT_FIELDS = [
    "BookName", "BookId", "Auth", "Category", "Publisher", "PublishTime",
    "NumStorage", "NumCanBorrow", "NumBookinged",
]


def _actor() -> str:
    current = auth_service.current_user
    return current.student_id if current else "system"


def _export_path(prefix: str, ext: str, explicit: str | None) -> str:
    if explicit:
        return explicit
    ensure_directories()
    stamp = dt.datetime.now().strftime("%Y%m%d_%H%M%S")
    return os.path.join(FILE_PATHS["export_dir"], f"{prefix}_{stamp}.{ext}")


def _normalize_key(key) -> str:
    return re.sub(r"[\s_\-]", "", str(key)).lower()


def _pick(record: dict, *keys: str) -> str:
    for key in keys:
        value = record.get(key)
        if value:
            return value
    return ""


def _load_records(file_path: str) -> list[dict]:
    """Read JSON (list of objects) or CSV (header row) into normalized dictionaries."""
    ext = os.path.splitext(file_path)[1].lower()
    if ext == ".json":
        with open(file_path, "r", encoding="utf-8-sig") as handle:
            data = json.load(handle)
        if isinstance(data, dict):
            lists = [v for v in data.values() if isinstance(v, list)]
            data = lists[0] if lists else [data]
    elif ext == ".csv":
        with open(file_path, "r", encoding="utf-8-sig", newline="") as handle:
            data = list(csv.DictReader(handle))
    else:
        raise ValueError("Unsupported file type. Please use a .json or .csv file.")
    if not isinstance(data, list):
        raise ValueError("The file must contain a list of records.")
    records = []
    for item in data:
        if isinstance(item, dict):
            records.append({
                _normalize_key(k): ("" if v is None else str(v).strip())
                for k, v in item.items() if k is not None
            })
    return records


def _summary(kind: str, total: int, added: int, failed: list[str]) -> str:
    text = f"Imported {added} of {total} {kind} record(s). Skipped {len(failed)}."
    for line in failed[:5]:
        text += f"\n  - {line}"
    if len(failed) > 5:
        text += f"\n  ... and {len(failed) - 5} more."
    return text


class DataService:
    # ---------- export ----------
    def export_users_csv(self, file_path=None) -> str | None:
        try:
            users = user_service.get_all_users()
            path = _export_path("users", "csv", file_path)
            with open(path, "w", newline="", encoding="utf-8") as handle:
                writer = csv.DictWriter(handle, fieldnames=USER_EXPORT_FIELDS)
                writer.writeheader()
                for user in users:
                    writer.writerow(user.to_dict())
            log_operation("EXPORT_USERS", _actor(), f"path={path} count={len(users)}")
            return path
        except (OSError, csv.Error) as exc:
            log_error("EXPORT_USERS", repr(exc))
            return None

    def export_books_json(self, file_path=None) -> str | None:
        try:
            books = book_service.get_all_books()
            path = _export_path("books", "json", file_path)
            with open(path, "w", encoding="utf-8") as handle:
                json.dump([b.to_dict() for b in books], handle, ensure_ascii=False, indent=2)
            log_operation("EXPORT_BOOKS_JSON", _actor(), f"path={path} count={len(books)}")
            return path
        except (OSError, TypeError, ValueError) as exc:
            log_error("EXPORT_BOOKS_JSON", repr(exc))
            return None

    def export_books_csv(self, file_path=None) -> str | None:
        try:
            books = book_service.get_all_books()
            path = _export_path("books", "csv", file_path)
            with open(path, "w", newline="", encoding="utf-8") as handle:
                writer = csv.DictWriter(handle, fieldnames=BOOK_EXPORT_FIELDS)
                writer.writeheader()
                for book in books:
                    writer.writerow(book.to_dict())
            log_operation("EXPORT_BOOKS_CSV", _actor(), f"path={path} count={len(books)}")
            return path
        except (OSError, csv.Error) as exc:
            log_error("EXPORT_BOOKS_CSV", repr(exc))
            return None

    # ---------- import ----------
    def import_books(self, file_path) -> tuple[bool, str]:
        try:
            records = _load_records(file_path)
        except (OSError, ValueError, csv.Error) as exc:
            log_error("IMPORT_BOOKS", repr(exc))
            return False, f"Could not read the file: {exc}"
        if not records:
            return False, "The file contains no records to import."
        added = 0
        failed: list[str] = []
        for index, record in enumerate(records, 1):
            publish = _pick(record, "publishtime", "publishdate", "date")
            if len(publish) > 10 and publish[10] in "T ":
                publish = publish[:10]
            ok, message = book_service.add_book(
                book_name=_pick(record, "bookname", "title", "name"),
                book_id=_pick(record, "bookid", "isbn", "id"),
                auth=_pick(record, "auth", "author"),
                category=_pick(record, "category") or None,
                publisher=_pick(record, "publisher") or None,
                publish_time=publish or None,
                num_storage=_pick(record, "numstorage", "stock", "quantity") or 0,
            )
            if ok:
                added += 1
            else:
                failed.append(f"record {index}: {message}")
        log_operation("IMPORT_BOOKS", _actor(), f"file={file_path} added={added} failed={len(failed)}")
        return True, _summary("book", len(records), added, failed)

    def import_users(self, file_path) -> tuple[bool, str]:
        try:
            records = _load_records(file_path)
        except (OSError, ValueError, csv.Error) as exc:
            log_error("IMPORT_USERS", repr(exc))
            return False, f"Could not read the file: {exc}"
        if not records:
            return False, "The file contains no records to import."
        added = 0
        failed: list[str] = []
        for index, record in enumerate(records, 1):
            sid = _pick(record, "studentid", "sid", "id")
            name = _pick(record, "name")
            password = _pick(record, "password", "pwd")
            tel = _pick(record, "tel", "phone", "contact", "email") or None
            role_text = _pick(record, "isadmin", "admin", "role").lower()
            is_admin = 1 if role_text in ("1", "true", "yes", "admin", "administrator") else 0
            err = first_error(
                validator.validate_student_id(sid),
                validator.validate_name(name),
                validator.validate_tel(tel or ""),
            )
            if err:
                failed.append(f"record {index}: {err}")
                continue
            if _HASH_RE.fullmatch(password):
                password_hash = password.lower()  # already an MD5 hash
            else:
                err = first_error(validator.validate_password(password))
                if err:
                    failed.append(f"record {index}: {err}")
                    continue
                password_hash = encryptor.md5_hash(password)
            ok, message = user_service.insert_user_record(sid, name, password_hash, tel, is_admin)
            if ok:
                added += 1
            else:
                failed.append(f"record {index}: {message}")
        log_operation("IMPORT_USERS", _actor(), f"file={file_path} added={added} failed={len(failed)}")
        return True, _summary("user", len(records), added, failed)


data_service = DataService()
