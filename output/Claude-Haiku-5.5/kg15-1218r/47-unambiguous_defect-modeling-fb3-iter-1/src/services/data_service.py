"""Import and export of user and book data in JSON and CSV formats."""
import csv
import json
import os
from datetime import datetime

from config.settings import FILE_PATHS
from services.book_service import book_service
from services.user_service import user_service
from utils.logger import log_error, log_operation

USER_EXPORT_FIELDS = ["student_id", "name", "tel", "is_admin", "create_time"]
BOOK_EXPORT_FIELDS = ["book_id", "book_name", "auth", "category", "publisher",
                      "publish_time", "num_storage", "num_can_borrow", "num_booked"]

USER_ALIASES = {
    "studentid": "student_id", "id": "student_id", "name": "name", "password": "password",
    "tel": "tel", "phone": "tel", "contact": "tel", "isadmin": "is_admin", "admin": "is_admin",
}
BOOK_ALIASES = {
    "bookname": "book_name", "title": "book_name", "bookid": "book_id", "id": "book_id",
    "auth": "auth", "author": "auth", "category": "category", "publisher": "publisher",
    "publishtime": "publish_time", "publicationtime": "publish_time",
    "numstorage": "num_storage", "stock": "num_storage", "quantity": "num_storage",
}


def _text(value):
    return "" if value is None else str(value).strip()


def _normalize_keys(record):
    return {str(k).strip().lower().replace("_", "").replace(" ", ""): v
            for k, v in record.items() if k is not None}


def _map_record(record, aliases):
    mapped = {}
    for key, value in _normalize_keys(record).items():
        if key in aliases:
            mapped[aliases[key]] = value
    return mapped


def _truthy(value):
    return _text(value).lower() in ("1", "true", "yes", "y", "admin")


def _timestamp():
    return datetime.now().strftime("%Y%m%d_%H%M%S")


class DataService:
    @staticmethod
    def _default_path(name, ext):
        return os.path.join(FILE_PATHS["export_dir"], f"{name}_{_timestamp()}.{ext}")

    @staticmethod
    def _prepare(path):
        directory = os.path.dirname(os.path.abspath(path))
        os.makedirs(directory, exist_ok=True)

    def export_users_csv(self, path=None):
        """Export user data (without password hashes) to CSV. Returns the path or None."""
        target = path or self._default_path("users", "csv")
        try:
            self._prepare(target)
            users = user_service.get_all_users()
            with open(target, "w", encoding="utf-8-sig", newline="") as fh:
                writer = csv.DictWriter(fh, fieldnames=USER_EXPORT_FIELDS)
                writer.writeheader()
                for user in users:
                    writer.writerow({
                        "student_id": user.student_id, "name": user.name, "tel": user.tel or "",
                        "is_admin": user.is_admin, "create_time": user.create_time or "",
                    })
        except (OSError, csv.Error) as exc:
            log_error("EXPORT_USERS", str(exc))
            return None
        log_operation("EXPORT", "system", f"users exported to {target}")
        return target

    def export_books_json(self, path=None):
        """Export book data to JSON. Returns the path or None."""
        target = path or self._default_path("books", "json")
        try:
            self._prepare(target)
            books = book_service.get_all_books()
            records = [{field: getattr(b, field) for field in BOOK_EXPORT_FIELDS} for b in books]
            with open(target, "w", encoding="utf-8") as fh:
                json.dump(records, fh, ensure_ascii=False, indent=2)
        except (OSError, TypeError, ValueError) as exc:
            log_error("EXPORT_BOOKS", str(exc))
            return None
        log_operation("EXPORT", "system", f"books exported to {target}")
        return target

    def load_records(self, path):
        """Read records from a JSON or CSV file. Returns a list of dicts or None on failure."""
        ext = os.path.splitext(str(path))[1].lower()
        try:
            with open(path, "r", encoding="utf-8-sig", newline="") as fh:
                if ext == ".json":
                    data = json.load(fh)
                    if isinstance(data, dict):
                        lists = [v for v in data.values() if isinstance(v, list)]
                        data = lists[0] if lists else None
                    if not isinstance(data, list):
                        return None
                    return [item for item in data if isinstance(item, dict)]
                if ext == ".csv":
                    return list(csv.DictReader(fh))
        except (FileNotFoundError, PermissionError, IsADirectoryError, OSError,
                ValueError, csv.Error) as exc:
            log_error("IMPORT", f"cannot read {path}: {exc}")
            return None
        log_error("IMPORT", f"unsupported file type: {path}")
        return None

    def import_users(self, path):
        """Import users from JSON/CSV. Passwords in the file are hashed on import. Returns (bool, message)."""
        records = self.load_records(path)
        if records is None:
            return False, "Could not read the file. Check the path and that it is a valid JSON or CSV file."
        added, errors = 0, []
        for index, raw in enumerate(records, start=1):
            data = _map_record(raw, USER_ALIASES)
            sid = _text(data.get("student_id"))
            ok, msg = user_service.register_user(sid, _text(data.get("name")),
                                                 _text(data.get("password")),
                                                 _text(data.get("tel")) or None)
            if ok:
                added += 1
                if _truthy(data.get("is_admin")):
                    user_service.set_user_role(sid, True)
            else:
                errors.append(f"record {index}: {msg}")
        return True, self._summary("users", added, errors)

    def import_books(self, path):
        """Import books from JSON/CSV. Returns (bool, message)."""
        records = self.load_records(path)
        if records is None:
            return False, "Could not read the file. Check the path and that it is a valid JSON or CSV file."
        added, errors = 0, []
        for index, raw in enumerate(records, start=1):
            data = _map_record(raw, BOOK_ALIASES)
            stock = _text(data.get("num_storage")) or "0"
            ok, msg = book_service.add_book(
                _text(data.get("book_name")), _text(data.get("book_id")), _text(data.get("auth")),
                _text(data.get("category")) or None, _text(data.get("publisher")) or None,
                _text(data.get("publish_time")) or None, stock)
            if ok:
                added += 1
            else:
                errors.append(f"record {index}: {msg}")
        return True, self._summary("books", added, errors)

    @staticmethod
    def _summary(kind, added, errors):
        message = f"Imported {added} {kind}; skipped {len(errors)}."
        if errors:
            message += " Details: " + " | ".join(errors[:5])
            if len(errors) > 5:
                message += f" (and {len(errors) - 5} more)"
        log_operation("IMPORT", "system", message)
        return message


data_service = DataService()
