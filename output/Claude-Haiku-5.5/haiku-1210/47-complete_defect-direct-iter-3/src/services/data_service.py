"""Import and export of user and book data in CSV and JSON formats."""
import csv
import json
import os
from datetime import datetime

from config.settings import FILE_PATHS
from services.auth_service import auth_service
from services.book_service import book_service
from services.user_service import user_service
from utils.logger import log_error, log_operation

EXPORT_USER_COLUMNS = ["StudentId", "Name", "IsAdmin", "tel", "CreateTime", "UpdateTime"]
EXPORT_BOOK_COLUMNS = [
    "BookName", "BookId", "Auth", "Category", "Publisher", "PublishTime",
    "NumStorage", "NumCanBorrow", "NumBookinged",
]
TRUE_VALUES = ("1", "true", "yes", "y", "admin", "administrator")


def _default_path(name, extension):
    stamp = datetime.now().strftime("%Y%m%d_%H%M%S")
    return os.path.join(FILE_PATHS["export_dir"], f"{name}_{stamp}.{extension}")


def _prepare_path(path):
    os.makedirs(os.path.dirname(os.path.abspath(path)), exist_ok=True)
    return path


def _normalise_key(key):
    return str(key).replace("_", "").replace(" ", "").lower()


def _pick(record, *names):
    """Return the first non-empty value among the candidate column names (case/underscore-insensitive)."""
    lookup = {_normalise_key(k): v for k, v in record.items()}
    for name in names:
        value = lookup.get(_normalise_key(name))
        if value is not None and str(value).strip() != "":
            return str(value).strip()
    return ""


class DataService:
    """Exports users to CSV and books to JSON/CSV; imports users and books from JSON/CSV."""

    # ----- export ----------------------------------------------------------
    def export_users_csv(self, path=None):
        try:
            target = _prepare_path(path or _default_path("users", "csv"))
            users = user_service.get_all_users()
            with open(target, "w", newline="", encoding="utf-8-sig") as handle:
                writer = csv.DictWriter(handle, fieldnames=EXPORT_USER_COLUMNS, extrasaction="ignore")
                writer.writeheader()
                for user in users:
                    writer.writerow(user)
            log_operation("EXPORT", auth_service.actor_id(), f"users -> {target}")
            return target
        except (OSError, csv.Error) as exc:
            log_error("EXPORT_USERS", str(exc))
            return None

    def export_books_json(self, path=None):
        try:
            target = _prepare_path(path or _default_path("books", "json"))
            payload = [{col: book.get(col) for col in EXPORT_BOOK_COLUMNS} for book in book_service.get_all_books()]
            with open(target, "w", encoding="utf-8") as handle:
                json.dump({"books": payload}, handle, ensure_ascii=False, indent=2)
            log_operation("EXPORT", auth_service.actor_id(), f"books -> {target}")
            return target
        except (OSError, TypeError, ValueError) as exc:
            log_error("EXPORT_BOOKS_JSON", str(exc))
            return None

    def export_books_csv(self, path=None):
        try:
            target = _prepare_path(path or _default_path("books", "csv"))
            books = book_service.get_all_books()
            with open(target, "w", newline="", encoding="utf-8-sig") as handle:
                writer = csv.DictWriter(handle, fieldnames=EXPORT_BOOK_COLUMNS, extrasaction="ignore")
                writer.writeheader()
                for book in books:
                    writer.writerow(book)
            log_operation("EXPORT", auth_service.actor_id(), f"books -> {target}")
            return target
        except (OSError, csv.Error) as exc:
            log_error("EXPORT_BOOKS_CSV", str(exc))
            return None

    # ----- import ----------------------------------------------------------
    def _load_records(self, path):
        """Return (records, error_message). records is None when the file cannot be used."""
        if not path:
            return None, "No file path was given."
        extension = os.path.splitext(path)[1].lower()
        try:
            if extension == ".json":
                with open(path, "r", encoding="utf-8-sig") as handle:
                    data = json.load(handle)
                if isinstance(data, dict):
                    for key in ("users", "books", "records", "data"):
                        if isinstance(data.get(key), list):
                            data = data[key]
                            break
                    else:
                        return None, "The JSON object does not contain a list of records."
                if not isinstance(data, list):
                    return None, "The JSON root must be a list of records."
                return [item for item in data if isinstance(item, dict)], ""
            if extension == ".csv":
                with open(path, "r", encoding="utf-8-sig", newline="") as handle:
                    return list(csv.DictReader(handle)), ""
            return None, "Unsupported file type. Use .json or .csv."
        except FileNotFoundError:
            return None, "File not found."
        except PermissionError:
            return None, "Permission denied while reading the file."
        except (OSError, ValueError, csv.Error) as exc:
            log_error("IMPORT_READ", str(exc))
            return None, f"Cannot read the file: {exc}"

    def import_books(self, path):
        records, error = self._load_records(path)
        if records is None:
            return False, error
        if not records:
            return False, "No records found in the file."
        imported, skipped, problems = 0, 0, []
        for index, record in enumerate(records, start=1):
            ok, message = book_service.add_book(
                book_name=_pick(record, "BookName", "title", "name"),
                book_id=_pick(record, "BookId", "book_id", "isbn", "id"),
                auth=_pick(record, "Auth", "author"),
                category=_pick(record, "Category") or None,
                publisher=_pick(record, "Publisher") or None,
                publish_time=_pick(record, "PublishTime", "publish_time", "publication_date") or None,
                num_storage=_pick(record, "NumStorage", "stock", "stock_quantity") or 0,
            )
            if ok:
                imported += 1
            else:
                skipped += 1
                if len(problems) < 5:
                    problems.append(f"record {index}: {message}")
        summary = f"Imported {imported} book(s), skipped {skipped}."
        if problems:
            summary += " Examples: " + "; ".join(problems)
        log_operation("IMPORT_BOOKS", auth_service.actor_id(), f"{path}: {summary}")
        return imported > 0, summary

    def import_users(self, path):
        records, error = self._load_records(path)
        if records is None:
            return False, error
        if not records:
            return False, "No records found in the file."
        imported, skipped, problems = 0, 0, []
        for index, record in enumerate(records, start=1):
            sid = _pick(record, "StudentId", "student_id", "id")
            ok, message = user_service.register_user(
                sid,
                _pick(record, "Name", "full_name"),
                _pick(record, "Password", "password"),
                _pick(record, "tel", "contact", "phone") or None,
            )
            if ok:
                imported += 1
                if _pick(record, "IsAdmin", "is_admin", "role").lower() in TRUE_VALUES:
                    user_service.set_user_role(sid, True)
            else:
                skipped += 1
                if len(problems) < 5:
                    problems.append(f"record {index}: {message}")
        summary = f"Imported {imported} user(s), skipped {skipped}."
        if problems:
            summary += " Examples: " + "; ".join(problems)
        log_operation("IMPORT_USERS", auth_service.actor_id(), f"{path}: {summary}")
        return imported > 0, summary


data_service = DataService()
