"""Import and export of user and book data in JSON and CSV formats."""

import csv
import datetime
import json
import os

from config.settings import FILE_PATHS
from services.auth_service import auth_service
from services.book_service import book_service
from services.user_service import user_service
from utils.logger import log_error, log_operation

USER_EXPORT_FIELDS = ["StudentId", "Name", "IsAdmin", "tel", "CreateTime"]

USER_ALIASES = {
    "studentid": "student_id",
    "sid": "student_id",
    "name": "name",
    "password": "password",
    "tel": "tel",
    "contact": "tel",
    "telephone": "tel",
}
BOOK_ALIASES = {
    "bookname": "book_name",
    "title": "book_name",
    "bookid": "book_id",
    "auth": "auth",
    "author": "auth",
    "category": "category",
    "publisher": "publisher",
    "publishtime": "publish_time",
    "publicationtime": "publish_time",
    "numstorage": "num_storage",
    "stock": "num_storage",
}


def _default_path(prefix: str, extension: str) -> str:
    os.makedirs(FILE_PATHS["export_dir"], exist_ok=True)
    stamp = datetime.datetime.now().strftime("%Y%m%d_%H%M%S")
    return os.path.join(FILE_PATHS["export_dir"], f"{prefix}_{stamp}.{extension}")


def _read_records(path: str) -> list:
    """Read records from a JSON (list or object with a list) or CSV file."""
    lower = path.lower()
    if lower.endswith(".json"):
        with open(path, encoding="utf-8") as handle:
            data = json.load(handle)
        if isinstance(data, dict):
            for key in ("users", "books", "records", "data"):
                if key in data:
                    data = data[key]
                    break
        if not isinstance(data, list):
            raise ValueError("JSON file must contain a list of records.")
        return data
    if lower.endswith(".csv"):
        with open(path, newline="", encoding="utf-8-sig") as handle:
            return list(csv.DictReader(handle))
    raise ValueError("Unsupported file type. Use a .json or .csv file.")


def _normalise(record: dict, aliases: dict) -> dict:
    result = {}
    for key, value in record.items():
        if key is None:
            continue
        normalised = str(key).replace("_", "").replace(" ", "").lower()
        if normalised in aliases:
            result[aliases[normalised]] = value
    return result


def _summary(imported: int, failures: list) -> str:
    text = f"Imported {imported} record(s); {len(failures)} rejected."
    if failures:
        text += " First problems: " + " | ".join(failures[:5])
    return text


class DataIOService:
    """Export and import of users and books."""

    def export_users_csv(self, path=None):
        """Export users (without password hashes) to CSV. Returns the path or None."""
        try:
            users = user_service.get_all_users()
            path = path or _default_path("users", "csv")
            os.makedirs(os.path.dirname(path) or ".", exist_ok=True)
            with open(path, "w", newline="", encoding="utf-8") as handle:
                writer = csv.DictWriter(handle, fieldnames=USER_EXPORT_FIELDS, extrasaction="ignore")
                writer.writeheader()
                for user in users:
                    writer.writerow(user)
            log_operation("export_users", auth_service.actor_id(), f"path={path} count={len(users)}")
            return path
        except (OSError, csv.Error) as exc:
            log_error("export_users", str(exc))
            return None

    def export_books_json(self, path=None):
        """Export all books to JSON. Returns the path or None."""
        try:
            books = book_service.list_books()
            path = path or _default_path("books", "json")
            os.makedirs(os.path.dirname(path) or ".", exist_ok=True)
            with open(path, "w", encoding="utf-8") as handle:
                json.dump(books, handle, ensure_ascii=False, indent=2, default=str)
            log_operation("export_books", auth_service.actor_id(), f"path={path} count={len(books)}")
            return path
        except (OSError, TypeError, ValueError) as exc:
            log_error("export_books", str(exc))
            return None

    def import_users(self, path: str) -> tuple:
        """Import users from a JSON or CSV file. Returns (success, message)."""
        try:
            records = _read_records(path)
        except FileNotFoundError:
            return False, f"File not found: {path}"
        except PermissionError:
            return False, f"Permission denied when reading: {path}"
        except (OSError, ValueError, UnicodeDecodeError, csv.Error) as exc:
            return False, f"Could not read the file: {exc}"

        imported, failures = 0, []
        for index, raw in enumerate(records, start=1):
            if not isinstance(raw, dict):
                failures.append(f"row {index}: not a valid record")
                continue
            rec = _normalise(raw, USER_ALIASES)
            ok, message = user_service.register_user(
                rec.get("student_id"), rec.get("name"), rec.get("password"), rec.get("tel") or None
            )
            if ok:
                imported += 1
            else:
                failures.append(f"row {index}: {message}")
        log_operation("import_users", auth_service.actor_id(), f"path={path} imported={imported}")
        return True, _summary(imported, failures)

    def import_books(self, path: str) -> tuple:
        """Import books from a JSON or CSV file. Returns (success, message)."""
        try:
            records = _read_records(path)
        except FileNotFoundError:
            return False, f"File not found: {path}"
        except PermissionError:
            return False, f"Permission denied when reading: {path}"
        except (OSError, ValueError, UnicodeDecodeError, csv.Error) as exc:
            return False, f"Could not read the file: {exc}"

        imported, failures = 0, []
        for index, raw in enumerate(records, start=1):
            if not isinstance(raw, dict):
                failures.append(f"row {index}: not a valid record")
                continue
            rec = _normalise(raw, BOOK_ALIASES)
            stock = rec.get("num_storage")
            if stock in (None, ""):
                stock = 0
            ok, message = book_service.add_book(
                rec.get("book_name"),
                rec.get("book_id"),
                rec.get("auth"),
                rec.get("category"),
                rec.get("publisher"),
                rec.get("publish_time"),
                stock,
            )
            if ok:
                imported += 1
            else:
                failures.append(f"row {index}: {message}")
        log_operation("import_books", auth_service.actor_id(), f"path={path} imported={imported}")
        return True, _summary(imported, failures)


data_io_service = DataIOService()
