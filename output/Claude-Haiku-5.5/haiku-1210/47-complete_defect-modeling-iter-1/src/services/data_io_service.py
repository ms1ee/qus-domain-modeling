"""Data import/export: users to CSV, books to JSON, and JSON/CSV import."""
import csv
import json
import os
from datetime import datetime

from config.settings import FILE_PATHS
from models.book import Book
from services.book_service import book_service
from services.user_service import user_service
from utils.database import DatabaseError, db_manager
from utils.logger import log_error, log_operation

USER_EXPORT_FIELDS = ["StudentId", "Name", "IsAdmin", "tel", "CreateTime", "UpdateTime"]


def _default_path(prefix, extension):
    os.makedirs(FILE_PATHS["export_dir"], exist_ok=True)
    stamp = datetime.now().strftime("%Y%m%d_%H%M%S")
    return os.path.join(FILE_PATHS["export_dir"], f"{prefix}_{stamp}.{extension}")


def _ensure_parent(path):
    directory = os.path.dirname(os.path.abspath(path))
    os.makedirs(directory, exist_ok=True)


def _normalize_key(key):
    return str(key).strip().lower().replace("_", "").replace(" ", "").replace("-", "")


def _normalize(item):
    if not isinstance(item, dict):
        raise ValueError("Each record must be an object with named fields.")
    return {_normalize_key(key): value for key, value in item.items()}


def _pick(data, *names):
    for name in names:
        value = data.get(name)
        if value is not None and str(value).strip() != "":
            return value
    return None


def _detect_kind(data):
    if "studentid" in data:
        return "user"
    if "bookid" in data:
        return "book"
    return None


def _read_json(path):
    with open(path, "r", encoding="utf-8") as handle:
        payload = json.load(handle)
    records = []
    if isinstance(payload, dict):
        for item in payload.get("users", []) or []:
            records.append(("user", _normalize(item)))
        for item in payload.get("books", []) or []:
            records.append(("book", _normalize(item)))
        return records
    if isinstance(payload, list):
        for item in payload:
            data = _normalize(item)
            kind = _detect_kind(data)
            if kind:
                records.append((kind, data))
        return records
    raise ValueError("Unsupported JSON structure.")


def _read_csv(path):
    with open(path, "r", encoding="utf-8-sig", newline="") as handle:
        reader = csv.DictReader(handle)
        if not reader.fieldnames:
            raise ValueError("The CSV file has no header row.")
        headers = {_normalize_key(name) for name in reader.fieldnames if name}
        if "studentid" in headers:
            kind = "user"
        elif "bookid" in headers:
            kind = "book"
        else:
            raise ValueError("The CSV header must contain StudentId or BookId.")
        records = []
        for row in reader:
            data = {_normalize_key(key): value for key, value in row.items() if key is not None}
            records.append((kind, data))
        return records


def _truthy(value):
    return value is not None and str(value).strip().lower() in ("1", "true", "yes", "y")


def _import_user(data):
    student_id = _pick(data, "studentid")
    ok, message = user_service.register_user(
        student_id,
        _pick(data, "name"),
        _pick(data, "password"),
        _pick(data, "tel", "contact"),
    )
    if ok and _truthy(_pick(data, "isadmin")):
        user_service.set_admin_role(student_id, True)
    return ok, message


def _import_book(data):
    return book_service.add_book(
        book_name=_pick(data, "bookname", "title"),
        book_id=_pick(data, "bookid"),
        auth=_pick(data, "auth", "author"),
        category=_pick(data, "category"),
        publisher=_pick(data, "publisher"),
        publish_time=_pick(data, "publishtime", "publishdate"),
        num_storage=_pick(data, "numstorage", "stock") or 0,
    )


class DataIOService:
    """Exports and imports user and book data."""

    def export_users_csv(self, path=None):
        """Export user data (without password hashes) as CSV. Returns the file path or None."""
        try:
            users = db_manager.execute_query(
                "SELECT StudentId, Name, IsAdmin, tel, CreateTime, UpdateTime FROM user ORDER BY StudentId"
            )
            target = path or _default_path("users", "csv")
            _ensure_parent(target)
            with open(target, "w", newline="", encoding="utf-8-sig") as handle:
                writer = csv.DictWriter(handle, fieldnames=USER_EXPORT_FIELDS)
                writer.writeheader()
                for row in users:
                    writer.writerow(row)
            log_operation("export_users", "system", f"file={target}; count={len(users)}")
            return target
        except (OSError, DatabaseError, csv.Error) as exc:
            log_error("export_users", str(exc))
            return None

    def export_books_json(self, path=None):
        """Export book data as JSON. Returns the file path or None."""
        try:
            rows = db_manager.execute_query("SELECT * FROM book ORDER BY BookId")
            data = [Book.from_row(row).to_export_dict() for row in rows]
            target = path or _default_path("books", "json")
            _ensure_parent(target)
            with open(target, "w", encoding="utf-8") as handle:
                json.dump(data, handle, ensure_ascii=False, indent=2)
            log_operation("export_books", "system", f"file={target}; count={len(data)}")
            return target
        except (OSError, DatabaseError, TypeError, ValueError) as exc:
            log_error("export_books", str(exc))
            return None

    def import_data(self, file_path):
        """Import users and books from a JSON or CSV file. Returns (bool, message)."""
        if not file_path:
            return False, "No file path was provided."
        extension = os.path.splitext(file_path)[1].lower()
        try:
            if extension == ".json":
                records = _read_json(file_path)
            elif extension == ".csv":
                records = _read_csv(file_path)
            else:
                return False, "Unsupported file type. Please use a .json or .csv file."
        except FileNotFoundError:
            log_error("import_data", f"file not found: {file_path}")
            return False, f"File not found: {file_path}"
        except PermissionError:
            log_error("import_data", f"permission denied: {file_path}")
            return False, "Permission denied: the file cannot be read."
        except (ValueError, csv.Error) as exc:
            log_error("import_data", str(exc))
            return False, f"The file could not be parsed: {exc}"
        except OSError as exc:
            log_error("import_data", str(exc))
            return False, f"File error: {exc}"

        if not records:
            return False, "No importable records were found in the file."
        added = {"user": 0, "book": 0}
        skipped = 0
        reasons = []
        for kind, data in records:
            if kind == "user":
                ok, message = _import_user(data)
            else:
                ok, message = _import_book(data)
            if ok:
                added[kind] += 1
            else:
                skipped += 1
                if len(reasons) < 5:
                    reasons.append(message)
        log_operation(
            "import_data", "system",
            f"file={file_path}; users={added['user']}; books={added['book']}; skipped={skipped}",
        )
        summary = (
            f"Import finished: {added['user']} user(s) and {added['book']} book(s) added, "
            f"{skipped} record(s) skipped."
        )
        if reasons:
            summary += " Reasons (first few): " + " | ".join(reasons)
        return True, summary


data_io_service = DataIOService()
