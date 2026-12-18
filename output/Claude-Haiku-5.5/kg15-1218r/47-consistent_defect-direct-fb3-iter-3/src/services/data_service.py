"""Batch import and export of users and books (JSON and CSV)."""
import csv
import datetime
import json
import os

from config.settings import FILE_PATHS
from services.auth_service import current_actor
from services.book_service import book_service
from services.user_service import user_service
from utils.database import db_manager
from utils.logger import log_error, log_operation

USER_EXPORT_FIELDS = ["StudentId", "Name", "IsAdmin", "tel", "CreateTime", "UpdateTime"]
BOOK_EXPORT_FIELDS = ["BookId", "BookName", "Auth", "Category", "Publisher", "PublishTime",
                      "NumStorage", "NumCanBorrow", "NumBookinged"]

USER_KEYS = {
    "student_id": ("StudentId", "student_id", "id"),
    "name": ("Name", "name"),
    "password": ("Password", "password", "pwd"),
    "tel": ("tel", "Tel", "contact", "phone"),
    "is_admin": ("IsAdmin", "is_admin", "admin"),
}
BOOK_KEYS = {
    "book_name": ("BookName", "book_name", "title", "Title"),
    "book_id": ("BookId", "book_id", "id", "ID", "isbn"),
    "auth": ("Auth", "author", "Author", "auth"),
    "category": ("Category", "category"),
    "publisher": ("Publisher", "publisher"),
    "publish_time": ("PublishTime", "publish_time", "publication_date"),
    "num_storage": ("NumStorage", "num_storage", "stock", "Stock"),
}


def _default_path(name, ext):
    stamp = datetime.datetime.now().strftime("%Y%m%d_%H%M%S")
    return os.path.join(FILE_PATHS["export_dir"], f"{name}_{stamp}.{ext}")


def _ensure_parent(path):
    os.makedirs(os.path.dirname(os.path.abspath(path)), exist_ok=True)


def _pick(record, names):
    for name in names:
        if name in record and record[name] is not None:
            return str(record[name]).strip()
    return ""


class DataService:
    """Import/export operations. Export returns a path or None; import returns (bool, str)."""

    def export_users_csv(self, path=None):
        rows = db_manager.execute_query(
            "SELECT StudentId, Name, IsAdmin, tel, CreateTime, UpdateTime FROM user ORDER BY StudentId"
        )
        target = path or _default_path("users", "csv")
        try:
            _ensure_parent(target)
            with open(target, "w", newline="", encoding="utf-8") as handle:
                writer = csv.DictWriter(handle, fieldnames=USER_EXPORT_FIELDS)
                writer.writeheader()
                writer.writerows(rows)
        except OSError as exc:
            log_error("EXPORT_USERS", str(exc))
            return None
        log_operation("EXPORT", current_actor(), f"users -> {target}")
        return target

    def export_books_json(self, path=None):
        rows = db_manager.execute_query(
            "SELECT BookId, BookName, Auth, Category, Publisher, PublishTime, NumStorage, "
            "NumCanBorrow, NumBookinged FROM book ORDER BY BookId"
        )
        target = path or _default_path("books", "json")
        try:
            _ensure_parent(target)
            with open(target, "w", encoding="utf-8") as handle:
                json.dump(rows, handle, ensure_ascii=False, indent=2, default=str)
        except OSError as exc:
            log_error("EXPORT_BOOKS", str(exc))
            return None
        log_operation("EXPORT", current_actor(), f"books -> {target}")
        return target

    def _read_records(self, path):
        """Read a JSON or CSV file into a list of dicts. Returns None on failure."""
        try:
            ext = os.path.splitext(path)[1].lower()
            if ext == ".json":
                with open(path, encoding="utf-8") as handle:
                    data = json.load(handle)
                if isinstance(data, dict):
                    for key in ("users", "books", "records", "data"):
                        if isinstance(data.get(key), list):
                            data = data[key]
                            break
                if not isinstance(data, list):
                    return None
                return [item for item in data if isinstance(item, dict)]
            if ext == ".csv":
                with open(path, newline="", encoding="utf-8-sig") as handle:
                    return list(csv.DictReader(handle))
            return None
        except (OSError, ValueError) as exc:
            log_error("IMPORT_READ", f"{path}: {exc}")
            return None

    def import_users(self, path):
        """Import users from JSON or CSV. Passwords are hashed on import."""
        records = self._read_records(path)
        if records is None:
            return False, "Could not read the file. Supported formats: .json and .csv."
        imported, skipped, errors = 0, 0, []
        for record in records:
            sid = _pick(record, USER_KEYS["student_id"])
            name = _pick(record, USER_KEYS["name"])
            password = _pick(record, USER_KEYS["password"])
            tel = _pick(record, USER_KEYS["tel"]) or None
            ok, msg = user_service.register_user(sid, name, password, tel)
            if not ok:
                skipped += 1
                if len(errors) < 5:
                    errors.append(f"{sid or '?'}: {msg}")
                continue
            imported += 1
            admin_flag = _pick(record, USER_KEYS["is_admin"]).lower()
            if admin_flag in ("1", "true", "yes", "y"):
                user_service.set_user_role(sid, True)
        log_operation("IMPORT", current_actor(), f"users from {path}: {imported} ok, {skipped} skipped")
        message = f"User import finished: {imported} imported, {skipped} skipped."
        if errors:
            message += " Examples: " + " | ".join(errors)
        return True, message

    def import_books(self, path):
        """Import books from JSON or CSV. Existing book IDs are skipped."""
        records = self._read_records(path)
        if records is None:
            return False, "Could not read the file. Supported formats: .json and .csv."
        imported, skipped, errors = 0, 0, []
        for record in records:
            stock = _pick(record, BOOK_KEYS["num_storage"]) or "0"
            ok, msg = book_service.add_book(
                _pick(record, BOOK_KEYS["book_name"]),
                _pick(record, BOOK_KEYS["book_id"]),
                _pick(record, BOOK_KEYS["auth"]),
                _pick(record, BOOK_KEYS["category"]) or None,
                _pick(record, BOOK_KEYS["publisher"]) or None,
                _pick(record, BOOK_KEYS["publish_time"]) or None,
                stock,
            )
            if ok:
                imported += 1
            else:
                skipped += 1
                if len(errors) < 5:
                    errors.append(f"{_pick(record, BOOK_KEYS['book_id']) or '?'}: {msg}")
        log_operation("IMPORT", current_actor(), f"books from {path}: {imported} ok, {skipped} skipped")
        message = f"Book import finished: {imported} imported, {skipped} skipped."
        if errors:
            message += " Examples: " + " | ".join(errors)
        return True, message


data_service = DataService()
