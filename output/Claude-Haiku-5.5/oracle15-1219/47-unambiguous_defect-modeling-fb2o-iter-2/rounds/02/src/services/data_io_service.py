"""Batch import and export of user and book data (JSON and CSV)."""
import csv
import json
import os
from datetime import datetime

from config.settings import FILE_PATHS
from services.auth_service import get_actor_id
from services.book_service import book_service
from services.user_service import user_service
from utils.logger import log_error, log_operation

BOOK_KEY_MAP = {
    "bookname": "book_name", "title": "book_name",
    "bookid": "book_id", "id": "book_id", "isbn": "book_id",
    "auth": "auth", "author": "auth",
    "category": "category",
    "publisher": "publisher",
    "publishtime": "publish_time",
    "numstorage": "num_storage", "stock": "num_storage", "quantity": "num_storage",
}

USER_KEY_MAP = {
    "studentid": "student_id", "id": "student_id",
    "name": "name",
    "password": "password",
    "tel": "tel", "contact": "tel", "phone": "tel",
}


def _normalize_record(record, key_map):
    result = {}
    for key, value in record.items():
        if key is None:
            continue
        mapped = key_map.get(str(key).replace("_", "").replace(" ", "").lower())
        if mapped and mapped not in result:
            result[mapped] = value
    return result


def _load_records(path):
    """Return (records, error_message). records is None when loading fails."""
    lower = path.lower()
    try:
        if lower.endswith(".json"):
            with open(path, "r", encoding="utf-8") as handle:
                data = json.load(handle)
            if isinstance(data, dict):
                lists = [value for value in data.values() if isinstance(value, list)]
                data = lists[0] if lists else []
            if not isinstance(data, list):
                return None, "JSON file must contain a list of records."
            return [item for item in data if isinstance(item, dict)], ""
        if lower.endswith(".csv"):
            with open(path, "r", encoding="utf-8-sig", newline="") as handle:
                return list(csv.DictReader(handle)), ""
        return None, "Unsupported file format. Use a .json or .csv file."
    except FileNotFoundError:
        log_error("load_records", f"file not found: {path}")
        return None, f"File not found: {path}"
    except PermissionError:
        log_error("load_records", f"permission denied: {path}")
        return None, f"Permission denied when reading: {path}"
    except IsADirectoryError:
        return None, f"Expected a file but found a directory: {path}"
    except (ValueError, UnicodeDecodeError, csv.Error) as exc:
        log_error("load_records", f"{path}: {exc}")
        return None, f"The file could not be parsed: {exc}"
    except OSError as exc:
        log_error("load_records", f"{path}: {exc}")
        return None, f"File error: {exc}"


class DataIOService:
    def _default_path(self, name, extension):
        os.makedirs(FILE_PATHS["export_dir"], exist_ok=True)
        stamp = datetime.now().strftime("%Y%m%d_%H%M%S")
        return os.path.join(FILE_PATHS["export_dir"], f"{name}_{stamp}.{extension}")

    # ----- export ---------------------------------------------------------
    def export_users_csv(self, path=None):
        """Export user data as CSV (password hashes are intentionally excluded)."""
        path = path or self._default_path("users", "csv")
        try:
            os.makedirs(os.path.dirname(os.path.abspath(path)), exist_ok=True)
            users = user_service.get_all_users()
            with open(path, "w", encoding="utf-8", newline="") as handle:
                writer = csv.writer(handle)
                writer.writerow(["StudentId", "Name", "IsAdmin", "tel", "CreateTime"])
                for user in users:
                    writer.writerow([user.student_id, user.name, user.is_admin,
                                     user.tel or "", user.create_time or ""])
            log_operation("export_users", get_actor_id(), f"file={path} count={len(users)}")
            return path
        except OSError as exc:
            log_error("export_users_csv", str(exc))
            return None

    def export_books_json(self, path=None):
        """Export book data as JSON."""
        path = path or self._default_path("books", "json")
        try:
            os.makedirs(os.path.dirname(os.path.abspath(path)), exist_ok=True)
            books = book_service.search_books()
            with open(path, "w", encoding="utf-8") as handle:
                json.dump([book.to_dict() for book in books], handle, ensure_ascii=False, indent=2)
            log_operation("export_books", get_actor_id(), f"file={path} count={len(books)}")
            return path
        except OSError as exc:
            log_error("export_books_json", str(exc))
            return None

    # ----- import ---------------------------------------------------------
    def import_books(self, path):
        records, error = _load_records(path)
        if records is None:
            return False, error
        added = 0
        failures = []
        for index, raw in enumerate(records, start=1):
            rec = _normalize_record(raw, BOOK_KEY_MAP)
            ok, message = book_service.add_book(
                rec.get("book_name"), rec.get("book_id"), rec.get("auth"),
                rec.get("category"), rec.get("publisher"), rec.get("publish_time"),
                rec.get("num_storage", 0),
            )
            if ok:
                added += 1
            else:
                failures.append(f"record {index}: {message}")
        log_operation("import_books", get_actor_id(),
                      f"file={path} added={added} failed={len(failures)}")
        summary = f"Imported {added} book(s); {len(failures)} record(s) failed."
        for line in failures[:10]:
            summary += f"\n  - {line}"
        if len(failures) > 10:
            summary += f"\n  ... and {len(failures) - 10} more"
        return True, summary

    def import_users(self, path):
        records, error = _load_records(path)
        if records is None:
            return False, error
        added = 0
        failures = []
        for index, raw in enumerate(records, start=1):
            rec = _normalize_record(raw, USER_KEY_MAP)
            ok, message = user_service.register_user(
                rec.get("student_id"), rec.get("name"), rec.get("password"), rec.get("tel"))
            if ok:
                added += 1
            else:
                failures.append(f"record {index}: {message}")
        log_operation("import_users", get_actor_id(),
                      f"file={path} added={added} failed={len(failures)}")
        summary = f"Imported {added} user(s); {len(failures)} record(s) failed."
        for line in failures[:10]:
            summary += f"\n  - {line}"
        if len(failures) > 10:
            summary += f"\n  ... and {len(failures) - 10} more"
        return True, summary


data_io_service = DataIOService()
