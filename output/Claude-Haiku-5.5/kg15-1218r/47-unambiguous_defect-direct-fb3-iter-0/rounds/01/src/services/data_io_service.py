"""Import and export of user and book data in CSV and JSON formats."""
import csv
import json
import os
from datetime import datetime

from config.settings import FILE_PATHS
from services.book_service import book_service
from services.user_service import user_service
from utils.errors import friendly_file_error
from utils.logger import log_error, log_operation
from utils.validators import validator  # noqa: F401  (validation happens in the services)

USER_EXPORT_FIELDS = ["StudentId", "Name", "IsAdmin", "tel", "CreateTime"]
TRUE_VALUES = ("1", "true", "yes", "y", "admin")


def _stamp():
    return datetime.now().strftime("%Y%m%d_%H%M%S")


def _normalize_key(key):
    return "".join(ch for ch in str(key).lower() if ch.isalnum())


def _normalize_record(record):
    return {_normalize_key(key): value for key, value in record.items() if key is not None}


def _pick(record, *names):
    """Return the first non-empty value among the given (normalized) field names."""
    for name in names:
        value = record.get(_normalize_key(name))
        if value is not None and str(value).strip() != "":
            return str(value).strip()
    return None


def _load_records(path):
    """Read records from a JSON or CSV file. Returns (records, error_message)."""
    extension = os.path.splitext(path)[1].lower()
    try:
        if extension == ".json":
            with open(path, "r", encoding="utf-8") as handle:
                data = json.load(handle)
            if isinstance(data, dict):
                for key in ("users", "books", "records", "data", "items"):
                    if isinstance(data.get(key), list):
                        data = data[key]
                        break
                else:
                    data = [data]
            if not isinstance(data, list):
                return None, "JSON content must be a list of records."
            return [item for item in data if isinstance(item, dict)], ""
        if extension == ".csv":
            with open(path, "r", encoding="utf-8-sig", newline="") as handle:
                return list(csv.DictReader(handle)), ""
        return None, "Unsupported file type. Use a .json or .csv file."
    except FileNotFoundError:
        return None, "File not found."
    except (PermissionError, IsADirectoryError, OSError) as exc:
        return None, f"Cannot read the file: {friendly_file_error(exc)}"
    except (ValueError, csv.Error) as exc:
        return None, f"Could not parse the file: {exc}"


class DataIOService:
    """Exports user data as CSV and book data as JSON; imports books or users from JSON/CSV."""

    def export_users_csv(self, path=None):
        """Write all users (without password hashes) to CSV. Returns the file path or None."""
        target = path or os.path.join(FILE_PATHS["export_dir"], f"users_{_stamp()}.csv")
        try:
            os.makedirs(os.path.dirname(os.path.abspath(target)), exist_ok=True)
            with open(target, "w", encoding="utf-8", newline="") as handle:
                writer = csv.DictWriter(handle, fieldnames=USER_EXPORT_FIELDS, extrasaction="ignore")
                writer.writeheader()
                for user in user_service.get_all_users():
                    writer.writerow(user)
        except OSError as exc:
            log_error("EXPORT_USERS", str(exc))
            print(f"  [Error] Export failed: {friendly_file_error(exc)}")
            return None
        log_operation("EXPORT_USERS", "admin", f"path={target}")
        return target

    def export_books_json(self, path=None):
        """Write all books to JSON. Returns the file path or None."""
        target = path or os.path.join(FILE_PATHS["export_dir"], f"books_{_stamp()}.json")
        try:
            os.makedirs(os.path.dirname(os.path.abspath(target)), exist_ok=True)
            with open(target, "w", encoding="utf-8") as handle:
                json.dump(book_service.get_all_books(), handle, ensure_ascii=False, indent=2, default=str)
        except OSError as exc:
            log_error("EXPORT_BOOKS", str(exc))
            print(f"  [Error] Export failed: {friendly_file_error(exc)}")
            return None
        log_operation("EXPORT_BOOKS", "admin", f"path={target}")
        return target

    def import_books(self, path):
        """Import books from a JSON or CSV file. Duplicate IDs are skipped. Returns (success, message)."""
        records, error = _load_records(path)
        if records is None:
            return False, error
        added, skipped, issues = 0, 0, []
        for index, raw in enumerate(records, start=1):
            rec = _normalize_record(raw)
            stock_text = _pick(rec, "NumStorage", "stock", "quantity") or "0"
            if not stock_text.isdigit():
                skipped += 1
                issues.append(f"record {index}: stock must be a non-negative integer")
                continue
            ok, message = book_service.add_book(
                _pick(rec, "BookName", "title") or "",
                _pick(rec, "BookId", "book_id", "id") or "",
                _pick(rec, "Auth", "author") or "",
                category=_pick(rec, "Category"),
                publisher=_pick(rec, "Publisher"),
                publish_time=_pick(rec, "PublishTime", "PublishDate"),
                num_storage=int(stock_text))
            if ok:
                added += 1
            else:
                skipped += 1
                issues.append(f"record {index}: {message}")
        summary = f"Import finished: {added} book(s) added, {skipped} skipped."
        if issues:
            summary += " Issues: " + "; ".join(issues[:3])
        log_operation("IMPORT_BOOKS", "admin", f"path={path} added={added} skipped={skipped}")
        return True, summary

    def import_users(self, path):
        """Import users from a JSON or CSV file. Passwords in the file are plain text and are hashed.
        Returns (success, message)."""
        records, error = _load_records(path)
        if records is None:
            return False, error
        added, skipped, issues = 0, 0, []
        for index, raw in enumerate(records, start=1):
            rec = _normalize_record(raw)
            sid = _pick(rec, "StudentId", "student_id", "id") or ""
            ok, message = user_service.register_user(
                sid,
                _pick(rec, "Name") or "",
                _pick(rec, "Password") or "",
                tel=_pick(rec, "tel", "contact", "phone"))
            if ok:
                added += 1
                admin_flag = (_pick(rec, "IsAdmin", "admin") or "0").lower() in TRUE_VALUES
                if admin_flag:
                    user_service.set_user_role(sid, True)
            else:
                skipped += 1
                issues.append(f"record {index}: {message}")
        summary = f"Import finished: {added} user(s) added, {skipped} skipped."
        if issues:
            summary += " Issues: " + "; ".join(issues[:3])
        log_operation("IMPORT_USERS", "admin", f"path={path} added={added} skipped={skipped}")
        return True, summary


data_io_service = DataIOService()
