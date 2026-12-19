"""Batch import and export of user and book data (JSON and CSV)."""
import csv
import json
import os
from datetime import datetime

from config.settings import EXPORT_DIR
from services.auth_service import auth_service
from services.book_service import book_service
from services.user_service import user_service
from utils.logger import log_error, log_operation


def _timestamp() -> str:
    return datetime.now().strftime("%Y%m%d_%H%M%S")


def _default_path(prefix, extension) -> str:
    return os.path.join(EXPORT_DIR, f"{prefix}_{_timestamp()}.{extension}")


def _error_text(exc) -> str:
    if isinstance(exc, FileNotFoundError):
        return "File not found."
    if isinstance(exc, PermissionError):
        return "Permission denied."
    if isinstance(exc, json.JSONDecodeError):
        return f"Invalid JSON: {exc}"
    if isinstance(exc, UnicodeDecodeError):
        return "The file must be UTF-8 encoded."
    if isinstance(exc, csv.Error):
        return f"Invalid CSV: {exc}"
    return f"{type(exc).__name__}: {exc}"


def _pick(record: dict, *keys):
    """Return the first non-empty value among the candidate keys (case-insensitive)."""
    lowered = {str(key).strip().lower(): value for key, value in record.items()}
    for key in keys:
        value = lowered.get(key.lower())
        if value is None:
            continue
        if str(value).strip() != "":
            return str(value)
    return None


def _read_records(path):
    extension = os.path.splitext(path)[1].lower()
    with open(path, "r", encoding="utf-8-sig", newline="") as handle:
        if extension == ".json":
            data = json.load(handle)
            if isinstance(data, dict):
                for value in data.values():
                    if isinstance(value, list):
                        data = value
                        break
            if not isinstance(data, list):
                raise ValueError("JSON file must contain a list of records.")
            return [record for record in data if isinstance(record, dict)]
        if extension == ".csv":
            return list(csv.DictReader(handle))
    raise ValueError("Unsupported file type. Use a .json or .csv file.")


class DataService:
    # ----- export ----------------------------------------------------------
    def export_users_csv(self, path=None):
        target = path or _default_path("users_export", "csv")
        users = user_service.get_all_users()
        try:
            os.makedirs(os.path.dirname(os.path.abspath(target)), exist_ok=True)
            with open(target, "w", encoding="utf-8", newline="") as handle:
                writer = csv.DictWriter(
                    handle,
                    fieldnames=["StudentId", "Name", "IsAdmin", "tel", "CreateTime", "UpdateTime"],
                    extrasaction="ignore",
                )
                writer.writeheader()
                writer.writerows(users)
        except (OSError, csv.Error) as exc:
            log_error("export_users_csv", str(exc))
            return False, f"Export failed: {_error_text(exc)}"
        log_operation("export_users", auth_service.actor(), f"{len(users)} users -> {target}")
        return True, f"Exported {len(users)} user(s) to {target}"

    def export_books_json(self, path=None):
        target = path or _default_path("books_export", "json")
        books = book_service.get_all_books()
        try:
            os.makedirs(os.path.dirname(os.path.abspath(target)), exist_ok=True)
            with open(target, "w", encoding="utf-8") as handle:
                json.dump(books, handle, ensure_ascii=False, indent=2, default=str)
        except (OSError, TypeError, ValueError) as exc:
            log_error("export_books_json", str(exc))
            return False, f"Export failed: {_error_text(exc)}"
        log_operation("export_books", auth_service.actor(), f"{len(books)} books -> {target}")
        return True, f"Exported {len(books)} book(s) to {target}"

    # ----- import ----------------------------------------------------------
    def import_books(self, path):
        try:
            records = _read_records(path)
        except (OSError, ValueError, json.JSONDecodeError, UnicodeDecodeError, csv.Error) as exc:
            log_error("import_books", f"{path}: {exc}")
            return False, f"Import failed: {_error_text(exc)}"
        imported, errors = 0, []
        for record in records:
            stock = _pick(record, "NumStorage", "num_storage", "stock") or "0"
            ok, message = book_service.add_book(
                _pick(record, "BookName", "book_name", "title", "name") or "",
                _pick(record, "BookId", "book_id", "id", "ISBN") or "",
                _pick(record, "Auth", "author", "auth") or "",
                category=_pick(record, "Category", "category"),
                publisher=_pick(record, "Publisher", "publisher"),
                publish_time=_pick(record, "PublishTime", "publish_time", "publication_date"),
                num_storage=stock,
            )
            if ok:
                imported += 1
            else:
                errors.append(message)
        log_operation("import_books", auth_service.actor(), f"{path}: imported={imported} rejected={len(errors)}")
        return True, self._summary("book", imported, errors)

    def import_users(self, path):
        try:
            records = _read_records(path)
        except (OSError, ValueError, json.JSONDecodeError, UnicodeDecodeError, csv.Error) as exc:
            log_error("import_users", f"{path}: {exc}")
            return False, f"Import failed: {_error_text(exc)}"
        imported, errors = 0, []
        for record in records:
            sid = _pick(record, "StudentId", "student_id", "id") or ""
            ok, message = user_service.register_user(
                sid,
                _pick(record, "Name", "name") or "",
                _pick(record, "Password", "password") or "",
                tel=_pick(record, "tel", "contact", "phone"),
            )
            if ok:
                imported += 1
                admin_flag = (_pick(record, "IsAdmin", "is_admin", "admin") or "0").strip().lower()
                if admin_flag in ("1", "true", "yes", "y"):
                    user_service.set_user_role(sid, True)
            else:
                errors.append(message)
        log_operation("import_users", auth_service.actor(), f"{path}: imported={imported} rejected={len(errors)}")
        return True, self._summary("user", imported, errors)

    @staticmethod
    def _summary(kind, imported, errors) -> str:
        text = f"Imported {imported} {kind}(s); {len(errors)} record(s) rejected."
        if errors:
            text += " First problems: " + " | ".join(errors[:5])
        return text


data_service = DataService()
