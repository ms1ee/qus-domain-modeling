"""Batch import and export of user and book data in JSON and CSV formats."""

import csv
import json
import os
from datetime import datetime

from config.settings import FILE_PATHS
from services.book_service import book_service
from services.user_service import user_service
from utils.database import DatabaseError
from utils.logger import get_current_actor, log_error, log_operation

USER_EXPORT_COLUMNS = ["StudentId", "Name", "IsAdmin", "tel", "CreateTime", "UpdateTime"]


def _default_path(name):
    stamp = datetime.now().strftime("%Y%m%d_%H%M%S")
    base, ext = os.path.splitext(name)
    return os.path.join(FILE_PATHS["export_dir"], f"{base}_{stamp}{ext}")


def _normalise_key(key):
    return str(key).strip().lower().replace("_", "").replace(" ", "")


def _pick(record, *names):
    for name in names:
        value = record.get(name)
        if value is not None and str(value).strip() != "":
            return str(value).strip()
    return None


def _truthy(value):
    return value is not None and str(value).strip().lower() in ("1", "true", "yes", "y", "admin")


def _load_records(path, collection_key):
    """Read records from a JSON or CSV file. Returns a list of dicts or None on failure."""
    try:
        extension = os.path.splitext(path)[1].lower()
        if extension == ".json":
            with open(path, "r", encoding="utf-8") as handle:
                data = json.load(handle)
            if isinstance(data, dict):
                data = data.get(collection_key, [])
            if not isinstance(data, list):
                raise ValueError("JSON root must be a list of records")
            records = data
        elif extension == ".csv":
            with open(path, "r", encoding="utf-8-sig", newline="") as handle:
                records = list(csv.DictReader(handle))
        else:
            log_error("IMPORT", f"Unsupported file type: {path}")
            return None
        return [{_normalise_key(k): v for k, v in rec.items()} for rec in records if isinstance(rec, dict)]
    except (OSError, ValueError, csv.Error, UnicodeDecodeError) as exc:
        log_error("IMPORT", f"{path}: {exc}")
        return None


class DataService:
    """Import and export operations. File errors yield None (export/import) with a logged error."""

    def export_users_csv(self, path=None):
        target = path or _default_path("users.csv")
        try:
            users = user_service.get_all_users()
            os.makedirs(os.path.dirname(os.path.abspath(target)), exist_ok=True)
            with open(target, "w", encoding="utf-8-sig", newline="") as handle:
                writer = csv.DictWriter(handle, fieldnames=USER_EXPORT_COLUMNS, extrasaction="ignore")
                writer.writeheader()
                writer.writerows(users)
        except (OSError, DatabaseError) as exc:
            log_error("EXPORT_USERS", str(exc))
            return None
        log_operation("EXPORT_USERS", get_current_actor(), f"Users exported to {target}")
        return target

    def export_books_json(self, path=None):
        target = path or _default_path("books.json")
        try:
            books = book_service.get_all_books()
            os.makedirs(os.path.dirname(os.path.abspath(target)), exist_ok=True)
            with open(target, "w", encoding="utf-8") as handle:
                json.dump(books, handle, ensure_ascii=False, indent=2, default=str)
        except (OSError, DatabaseError) as exc:
            log_error("EXPORT_BOOKS", str(exc))
            return None
        log_operation("EXPORT_BOOKS", get_current_actor(), f"Books exported to {target}")
        return target

    def import_books(self, path):
        """Import books from JSON or CSV. Returns (imported, skipped) or None if the file cannot be read."""
        records = _load_records(path, "books")
        if records is None:
            return None
        imported = skipped = 0
        for rec in records:
            ok, _ = book_service.add_book(
                book_name=_pick(rec, "bookname", "title"),
                book_id=_pick(rec, "bookid", "isbn", "id"),
                auth=_pick(rec, "auth", "author"),
                category=_pick(rec, "category"),
                publisher=_pick(rec, "publisher"),
                publish_time=_pick(rec, "publishtime", "publicationtime", "date"),
                num_storage=_pick(rec, "numstorage", "stock", "stockquantity") or 0,
            )
            if ok:
                imported += 1
            else:
                skipped += 1
        log_operation("IMPORT_BOOKS", get_current_actor(), f"{path}: imported={imported} skipped={skipped}")
        return imported, skipped

    def import_users(self, path):
        """Import users from JSON or CSV. Returns (imported, skipped) or None if the file cannot be read."""
        records = _load_records(path, "users")
        if records is None:
            return None
        imported = skipped = 0
        for rec in records:
            sid = _pick(rec, "studentid", "id")
            ok, _ = user_service.register_user(
                sid,
                _pick(rec, "name"),
                _pick(rec, "password") or "",
                _pick(rec, "tel", "contact"),
            )
            if ok:
                imported += 1
                if _truthy(_pick(rec, "isadmin")):
                    user_service.set_permission(sid, True)
            else:
                skipped += 1
        log_operation("IMPORT_USERS", get_current_actor(), f"{path}: imported={imported} skipped={skipped}")
        return imported, skipped


data_service = DataService()
