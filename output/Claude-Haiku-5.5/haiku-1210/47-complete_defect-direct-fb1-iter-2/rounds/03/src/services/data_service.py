"""Batch import and export of user and book data in JSON and CSV formats."""
import csv
import json
import os
from datetime import datetime

from config.settings import FILE_PATHS, ensure_directories
from services.auth_service import auth_service
from services.book_service import book_service
from services.user_service import user_service
from utils.database import DB_ERROR_MESSAGE, guarded
from utils.logger import log_error, log_operation

USER_EXPORT_FIELDS = ["StudentId", "Name", "IsAdmin", "tel", "CreateTime"]
BOOK_EXPORT_FIELDS = ["BookName", "BookId", "Auth", "Category", "Publisher",
                      "PublishTime", "NumStorage", "NumCanBorrow", "NumBookinged"]


def _default_path(prefix, extension):
    ensure_directories()
    stamp = datetime.now().strftime("%Y%m%d_%H%M%S")
    return os.path.join(FILE_PATHS["export_dir"], f"{prefix}_{stamp}.{extension}")


def _pick(record, *names):
    """Return the first non-empty value among the candidate key names (case-insensitive)."""
    lowered = {str(key).strip().lower(): value for key, value in record.items()}
    for name in names:
        value = lowered.get(name.lower())
        if value is not None and str(value).strip() != "":
            return str(value).strip()
    return None


def _truthy(value):
    return str(value).strip().lower() in ("1", "true", "yes", "y", "admin")


def _summary(kind, added, errors):
    message = f"Imported {added} {kind} record(s)."
    if errors:
        message += f" {len(errors)} record(s) failed: " + "; ".join(errors[:5])
        if len(errors) > 5:
            message += " ..."
    return message


class DataService:
    """Import and export operations."""

    @guarded(lambda: None)
    def export_users_csv(self, path=None):
        path = path or _default_path("users", "csv")
        users = user_service.get_all_users()
        try:
            with open(path, "w", newline="", encoding="utf-8") as handle:
                writer = csv.DictWriter(handle, fieldnames=USER_EXPORT_FIELDS)
                writer.writeheader()
                for user in users:
                    writer.writerow({
                        "StudentId": user.student_id,
                        "Name": user.name,
                        "IsAdmin": 1 if user.is_admin else 0,
                        "tel": user.tel or "",
                        "CreateTime": user.create_time or "",
                    })
        except (OSError, csv.Error) as exc:
            log_error("export_users_csv", str(exc))
            return None
        log_operation("export", auth_service.actor(), f"Exported {len(users)} users to {path}")
        return path

    @guarded(lambda: None)
    def export_books_json(self, path=None):
        path = path or _default_path("books", "json")
        books = [book.to_dict() for book in book_service.get_all_books()]
        try:
            with open(path, "w", encoding="utf-8") as handle:
                json.dump(books, handle, ensure_ascii=False, indent=2)
        except (OSError, TypeError, ValueError) as exc:
            log_error("export_books_json", str(exc))
            return None
        log_operation("export", auth_service.actor(), f"Exported {len(books)} books to {path}")
        return path

    def _read_records(self, path):
        """Read a JSON or CSV file into a list of dict records. Returns None on failure."""
        lowered = path.lower()
        try:
            if lowered.endswith(".json"):
                with open(path, "r", encoding="utf-8") as handle:
                    data = json.load(handle)
                if isinstance(data, dict):
                    for key in ("users", "books", "data", "records"):
                        if isinstance(data.get(key), list):
                            data = data[key]
                            break
                    else:
                        return None
                if isinstance(data, list) and all(isinstance(item, dict) for item in data):
                    return data
                return None
            if lowered.endswith(".csv"):
                with open(path, "r", newline="", encoding="utf-8-sig") as handle:
                    return list(csv.DictReader(handle))
        except (OSError, ValueError, csv.Error) as exc:
            log_error("read_records", f"{path}: {exc}")
            return None
        return None

    @guarded(lambda: (False, DB_ERROR_MESSAGE))
    def import_books(self, path):
        records = self._read_records(path) if path else None
        if records is None:
            return False, "Could not read the file. Check the path and that the format is JSON or CSV."
        added, errors = 0, []
        for index, record in enumerate(records, start=1):
            stock = _pick(record, "NumStorage", "num_storage", "stock")
            ok, message = book_service.add_book(
                book_name=_pick(record, "BookName", "book_name", "title") or "",
                book_id=_pick(record, "BookId", "book_id", "ISBN") or "",
                auth=_pick(record, "Auth", "author") or "",
                category=_pick(record, "Category", "category"),
                publisher=_pick(record, "Publisher", "publisher"),
                publish_time=_pick(record, "PublishTime", "publish_time"),
                num_storage=stock if stock is not None else "0",
            )
            if ok:
                added += 1
            else:
                errors.append(f"record {index}: {message}")
        log_operation("import", auth_service.actor(), f"Imported {added} books from {path}")
        return added > 0 or not errors, _summary("book", added, errors)

    @guarded(lambda: (False, DB_ERROR_MESSAGE))
    def import_users(self, path):
        records = self._read_records(path) if path else None
        if records is None:
            return False, "Could not read the file. Check the path and that the format is JSON or CSV."
        added, errors = 0, []
        for index, record in enumerate(records, start=1):
            student_id = _pick(record, "StudentId", "student_id", "id") or ""
            ok, message = user_service.register_user(
                student_id,
                _pick(record, "Name", "name") or "",
                _pick(record, "Password", "password") or "",
                _pick(record, "tel", "Tel", "contact", "phone"),
            )
            if ok:
                added += 1
                admin_flag = _pick(record, "IsAdmin", "is_admin", "admin")
                if admin_flag is not None and _truthy(admin_flag):
                    user_service.set_user_permission(student_id, True)
            else:
                errors.append(f"record {index}: {message}")
        log_operation("import", auth_service.actor(), f"Imported {added} users from {path}")
        return added > 0 or not errors, _summary("user", added, errors)


data_service = DataService()
