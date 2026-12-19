"""Batch import and export of user and book data (JSON and CSV)."""
import csv
import datetime
import json
import os
import re

from config.settings import FILE_PATHS
from services.book_service import book_service
from services.user_service import user_service
from utils.logger import log_error, log_operation

USER_EXPORT_FIELDS = ["StudentId", "Name", "IsAdmin", "tel", "CreateTime"]


def _timestamp():
    return datetime.datetime.now().strftime("%Y%m%d_%H%M%S")


def _default_path(prefix, ext):
    return os.path.join(FILE_PATHS["export_dir"], f"{prefix}_{_timestamp()}.{ext}")


def _prepare(path):
    directory = os.path.dirname(os.path.abspath(path))
    os.makedirs(directory, exist_ok=True)


def _clean(value):
    if value is None:
        return None
    text_value = str(value).strip()
    return text_value if text_value else None


def _normalize_key(key):
    return re.sub(r"[\s_\-]", "", str(key)).lower()


def _pick(record, *names):
    for name in names:
        if name in record and _clean(record[name]) is not None:
            return _clean(record[name])
    return None


def _load_records(path):
    """Load records from a JSON or CSV file. Keys are normalized for lookup."""
    ext = os.path.splitext(path)[1].lower()
    if ext == ".json":
        with open(path, encoding="utf-8-sig") as handle:
            data = json.load(handle)
        if isinstance(data, dict):
            for key in ("books", "users", "data", "records"):
                if isinstance(data.get(key), list):
                    data = data[key]
                    break
            else:
                raise ValueError("The JSON object does not contain a list of records.")
        if not isinstance(data, list):
            raise ValueError("The JSON file must contain a list of records.")
        return [{_normalize_key(k): v for k, v in item.items()} for item in data if isinstance(item, dict)]
    if ext == ".csv":
        with open(path, newline="", encoding="utf-8-sig") as handle:
            reader = csv.DictReader(handle)
            return [
                {_normalize_key(k): v for k, v in row.items() if k is not None}
                for row in reader
            ]
    raise ValueError("Unsupported file type. Use a .json or .csv file.")


class DataService:
    def export_users_csv(self, path=None):
        """Export users to CSV (passwords are never exported). Returns (bool, str)."""
        path = path or _default_path("users", "csv")
        try:
            _prepare(path)
            users = user_service.get_all_users()
            with open(path, "w", newline="", encoding="utf-8-sig") as handle:
                writer = csv.DictWriter(handle, fieldnames=USER_EXPORT_FIELDS, extrasaction="ignore")
                writer.writeheader()
                for user in users:
                    writer.writerow(user)
        except OSError as exc:
            log_error("export_users", str(exc))
            return False, "Export failed: unable to write the file. Check the path and permissions."
        log_operation("export_users", "admin", f"{len(users)} users to CSV")
        return True, f"Exported {len(users)} user(s) to {path}. Passwords are not included."

    def export_books_json(self, path=None):
        """Export books to JSON. Returns (bool, str)."""
        path = path or _default_path("books", "json")
        try:
            _prepare(path)
            books = book_service.get_all_books()
            with open(path, "w", encoding="utf-8") as handle:
                json.dump(books, handle, ensure_ascii=False, indent=2, default=str)
        except OSError as exc:
            log_error("export_books", str(exc))
            return False, "Export failed: unable to write the file. Check the path and permissions."
        log_operation("export_books", "admin", f"{len(books)} books to JSON")
        return True, f"Exported {len(books)} book(s) to {path}."

    def import_books(self, path):
        """Import books from a JSON or CSV file. Returns (bool, str)."""
        try:
            records = _load_records(path)
        except FileNotFoundError:
            return False, "File not found."
        except PermissionError:
            return False, "Permission denied when reading the file."
        except (ValueError, UnicodeDecodeError, csv.Error) as exc:
            return False, f"Invalid file content: {exc}"
        except OSError:
            return False, "Unable to read the file."
        if not records:
            return False, "No records found in the file."
        added, failures = 0, []
        for index, rec in enumerate(records, start=1):
            ok, msg = book_service.add_book(
                book_name=_pick(rec, "bookname", "title", "name") or "",
                book_id=_pick(rec, "bookid", "id", "isbn") or "",
                auth=_pick(rec, "auth", "author") or "",
                category=_pick(rec, "category"),
                publisher=_pick(rec, "publisher"),
                publish_time=_pick(rec, "publishtime", "publicationtime", "publishdate"),
                num_storage=_pick(rec, "numstorage", "stock", "quantity") or 0,
            )
            if ok:
                added += 1
            else:
                failures.append(f"record {index}: {msg}")
        log_operation("import_books", "admin", f"added={added} failed={len(failures)}")
        summary = f"Imported {added} of {len(records)} book record(s)."
        if failures:
            summary += " Failed: " + "; ".join(failures[:5])
            if len(failures) > 5:
                summary += f" (and {len(failures) - 5} more)"
        return True, summary

    def import_users(self, path):
        """Import users from a JSON or CSV file. Passwords in the file are hashed on import."""
        try:
            records = _load_records(path)
        except FileNotFoundError:
            return False, "File not found."
        except PermissionError:
            return False, "Permission denied when reading the file."
        except (ValueError, UnicodeDecodeError, csv.Error) as exc:
            return False, f"Invalid file content: {exc}"
        except OSError:
            return False, "Unable to read the file."
        if not records:
            return False, "No records found in the file."
        added, failures = 0, []
        for index, rec in enumerate(records, start=1):
            sid = _pick(rec, "studentid", "id") or ""
            ok, msg = user_service.register_user(
                sid,
                _pick(rec, "name") or "",
                _pick(rec, "password") or "",
                _pick(rec, "tel", "contact", "phone"),
            )
            if ok:
                added += 1
                flag = str(_pick(rec, "isadmin", "admin") or "0").lower()
                if flag in ("1", "true", "yes", "y"):
                    user_service.set_admin_flag(sid, True)
            else:
                failures.append(f"record {index}: {msg}")
        log_operation("import_users", "admin", f"added={added} failed={len(failures)}")
        summary = f"Imported {added} of {len(records)} user record(s)."
        if failures:
            summary += " Failed: " + "; ".join(failures[:5])
            if len(failures) > 5:
                summary += f" (and {len(failures) - 5} more)"
        return True, summary


data_service = DataService()
