"""Data import and export in JSON and CSV formats."""
import csv
import datetime
import json
import os

from config.settings import FILE_PATHS
from services.book_service import book_service
from services.user_service import user_service
from utils.logger import log_error, log_operation

USER_EXPORT_FIELDS = ["StudentId", "Name", "IsAdmin", "Tel", "CreateTime"]
BOOK_EXPORT_FIELDS = [
    "BookName", "BookId", "Auth", "Category", "Publisher", "PublishTime",
    "NumStorage", "NumCanBorrow", "NumBookinged",
]


def _default_export_path(prefix, extension):
    stamp = datetime.datetime.now().strftime("%Y%m%d_%H%M%S")
    return os.path.join(FILE_PATHS["export_dir"], f"{prefix}_{stamp}.{extension}")


def _pick(record, *keys):
    lowered = {str(k).strip().lower(): v for k, v in record.items()}
    for key in keys:
        value = lowered.get(key.lower())
        if value is not None and str(value).strip() != "":
            return str(value).strip()
    return None


def _load_records(path):
    """Read JSON or CSV records. Returns a list of dicts, or None on failure."""
    try:
        if path.lower().endswith(".json"):
            with open(path, "r", encoding="utf-8") as handle:
                data = json.load(handle)
            if isinstance(data, dict):
                for key in ("books", "users", "records", "data"):
                    if isinstance(data.get(key), list):
                        data = data[key]
                        break
            if not isinstance(data, list):
                raise ValueError("JSON file must contain a list of records")
            return [item for item in data if isinstance(item, dict)]
        if path.lower().endswith(".csv"):
            with open(path, "r", newline="", encoding="utf-8-sig") as handle:
                return list(csv.DictReader(handle))
        raise ValueError("Unsupported file type. Use .json or .csv")
    except FileNotFoundError:
        log_error("IMPORT", f"file not found: {path}")
        return None
    except PermissionError:
        log_error("IMPORT", f"permission denied: {path}")
        return None
    except (json.JSONDecodeError, UnicodeDecodeError, ValueError, OSError) as exc:
        log_error("IMPORT", f"cannot read {path}: {exc}")
        return None


class DataService:
    def export_users_csv(self, path=None):
        """Export user data (without password hashes) as CSV. Returns the path or None."""
        try:
            users = user_service.get_all_users()
            if users is None:
                return None
            target = path or _default_export_path("users", "csv")
            os.makedirs(os.path.dirname(os.path.abspath(target)), exist_ok=True)
            with open(target, "w", newline="", encoding="utf-8") as handle:
                writer = csv.writer(handle)
                writer.writerow(USER_EXPORT_FIELDS)
                for user in users:
                    writer.writerow([
                        user.student_id, user.name, user.is_admin, user.tel or "", user.create_time or "",
                    ])
            log_operation("EXPORT", "admin", f"users exported to {target}")
            return target
        except (FileNotFoundError, PermissionError, OSError) as exc:
            log_error("EXPORT", f"user export failed: {exc}")
            return None

    def export_books_json(self, path=None):
        """Export book data as JSON. Returns the path or None."""
        try:
            books = book_service.get_all_books()
            if books is None:
                return None
            records = [
                {
                    "BookName": b.book_name, "BookId": b.book_id, "Auth": b.auth,
                    "Category": b.category, "Publisher": b.publisher, "PublishTime": b.publish_time,
                    "NumStorage": b.num_storage, "NumCanBorrow": b.num_can_borrow, "NumBookinged": b.num_booked,
                }
                for b in books
            ]
            target = path or _default_export_path("books", "json")
            os.makedirs(os.path.dirname(os.path.abspath(target)), exist_ok=True)
            with open(target, "w", encoding="utf-8") as handle:
                json.dump(records, handle, ensure_ascii=False, indent=2)
            log_operation("EXPORT", "admin", f"books exported to {target}")
            return target
        except (FileNotFoundError, PermissionError, OSError, TypeError) as exc:
            log_error("EXPORT", f"book export failed: {exc}")
            return None

    def import_books(self, path):
        """Import books from JSON or CSV. Duplicate or invalid rows are rejected."""
        records = _load_records(path)
        if records is None:
            return False, f"Could not read '{path}'. Check that the file exists, is readable and well formed."
        added, rejected, errors = 0, 0, []
        for record in records:
            ok, msg = book_service.add_book(
                _pick(record, "title", "book_name", "BookName") or "",
                _pick(record, "book_id", "BookId", "id") or "",
                _pick(record, "author", "auth", "Auth") or "",
                _pick(record, "category", "Category"),
                _pick(record, "publisher", "Publisher"),
                _pick(record, "publish_time", "PublishTime"),
                _pick(record, "num_storage", "NumStorage", "stock", "quantity") or "0",
            )
            if ok:
                added += 1
            else:
                rejected += 1
                if len(errors) < 5:
                    errors.append(msg)
        summary = f"Book import finished: {added} added, {rejected} rejected."
        if errors:
            summary += " First errors: " + " | ".join(errors)
        log_operation("IMPORT", "admin", f"books from {path}: added={added} rejected={rejected}")
        return True, summary

    def import_users(self, path):
        """Import users from JSON or CSV. Plain-text passwords in the file are hashed on import."""
        records = _load_records(path)
        if records is None:
            return False, f"Could not read '{path}'. Check that the file exists, is readable and well formed."
        added, rejected, errors = 0, 0, []
        for record in records:
            role_text = (_pick(record, "is_admin", "IsAdmin") or "0").lower()
            ok, msg = user_service.add_user(
                _pick(record, "student_id", "StudentId") or "",
                _pick(record, "name", "Name") or "",
                _pick(record, "password", "Password") or "",
                _pick(record, "tel", "Tel"),
                role_text in ("1", "true", "yes", "y", "admin"),
            )
            if ok:
                added += 1
            else:
                rejected += 1
                if len(errors) < 5:
                    errors.append(msg)
        summary = f"User import finished: {added} added, {rejected} rejected."
        if errors:
            summary += " First errors: " + " | ".join(errors)
        log_operation("IMPORT", "admin", f"users from {path}: added={added} rejected={rejected}")
        return True, summary


data_service = DataService()
