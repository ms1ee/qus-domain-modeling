"""Import and export of user and book data in JSON and CSV formats."""

import csv
import io
import json
import os
from datetime import datetime

from config.settings import FILE_PATHS
from services.auth_service import auth_service
from services.book_service import book_service
from services.user_service import user_service
from utils.logger import log_error, log_operation

BOOK_FIELDS = {
    "bookname": "book_name", "title": "book_name",
    "bookid": "book_id", "id": "book_id",
    "auth": "author", "author": "author",
    "category": "category",
    "publisher": "publisher",
    "publishtime": "publish_time", "publishdate": "publish_time", "publicationtime": "publish_time",
    "numstorage": "num_storage", "stock": "num_storage", "quantity": "num_storage",
}
USER_FIELDS = {
    "studentid": "student_id", "id": "student_id",
    "name": "name",
    "password": "password",
    "tel": "tel", "contact": "tel",
    "isadmin": "is_admin", "admin": "is_admin",
}
TRUE_VALUES = {"1", "true", "yes", "y"}
USER_EXPORT_COLUMNS = ["StudentId", "Name", "IsAdmin", "tel", "CreateTime"]
BOOK_EXPORT_COLUMNS = [
    "BookName", "BookId", "Auth", "Category", "Publisher",
    "PublishTime", "NumStorage", "NumCanBorrow", "NumBookinged",
]


def _operator():
    user = auth_service.current_user
    return user.student_id if user else None


def _text(value) -> str:
    return "" if value is None else str(value).strip()


def _norm_key(key) -> str:
    return str(key).strip().lower().replace("_", "").replace(" ", "")


def _normalize(record: dict, mapping: dict) -> dict:
    result = {}
    for key, value in record.items():
        mapped = mapping.get(_norm_key(key))
        if mapped is None:
            continue
        result[mapped] = value
    return result


def _default_path(name, ext):
    stamp = datetime.now().strftime("%Y%m%d_%H%M%S")
    return os.path.join(FILE_PATHS["export_dir"], f"{name}_{stamp}.{ext}")


def _read_json(path, root_key):
    try:
        with open(path, "r", encoding="utf-8") as handle:
            data = json.load(handle)
    except FileNotFoundError:
        return None, f"File not found: {path}"
    except PermissionError:
        return None, f"Permission denied when reading: {path}"
    except (json.JSONDecodeError, UnicodeDecodeError):
        return None, "The JSON file is malformed or not UTF-8 encoded."
    except OSError as exc:
        return None, f"Cannot read file: {exc}"
    if isinstance(data, dict):
        data = data.get(root_key, data.get("records"))
    if not isinstance(data, list):
        return None, f"JSON must be a list of records or an object containing a '{root_key}' list."
    return [item for item in data if isinstance(item, dict)], None


def _read_csv(path):
    try:
        with open(path, "r", encoding="utf-8-sig", newline="") as handle:
            return list(csv.DictReader(handle)), None
    except FileNotFoundError:
        return None, f"File not found: {path}"
    except PermissionError:
        return None, f"Permission denied when reading: {path}"
    except (csv.Error, UnicodeDecodeError) as exc:
        return None, f"Malformed CSV file: {exc}"
    except OSError as exc:
        return None, f"Cannot read file: {exc}"


def _load_records(path, root_key):
    target = _text(path).strip('"')
    if not target:
        return None, "No file path was provided."
    ext = os.path.splitext(target)[1].lower()
    if ext == ".json":
        records, error = _read_json(target, root_key)
    elif ext == ".csv":
        records, error = _read_csv(target)
    else:
        return None, "Unsupported file type. Use a .json or .csv file."
    if error:
        return None, error
    if not records:
        return None, "The file contains no usable records."
    return records, None


def _write_file(path, text):
    try:
        directory = os.path.dirname(os.path.abspath(path))
        os.makedirs(directory, exist_ok=True)
        with open(path, "w", encoding="utf-8", newline="") as handle:
            handle.write(text)
        return True, ""
    except PermissionError:
        return False, f"Permission denied when writing: {path}"
    except OSError as exc:
        return False, f"Cannot write file: {exc}"


def _book_row(book):
    return {
        "BookName": book.book_name,
        "BookId": book.book_id,
        "Auth": book.author,
        "Category": book.category or "",
        "Publisher": book.publisher or "",
        "PublishTime": book.publish_time or "",
        "NumStorage": book.num_storage,
        "NumCanBorrow": book.num_can_borrow,
        "NumBookinged": book.num_booked,
    }


class ImportExportService:
    """Exports user/book data and imports records from JSON or CSV files."""

    # ---- export -------------------------------------------------------------
    def export_users_csv(self, path=None):
        """Export users to CSV. Password hashes are excluded for security."""
        target = path or _default_path("users", "csv")
        users = user_service.get_all_users()
        buffer = io.StringIO()
        writer = csv.writer(buffer)
        writer.writerow(USER_EXPORT_COLUMNS)
        for user in users:
            writer.writerow([user.student_id, user.name, user.is_admin, user.tel or "", user.create_time or ""])
        ok, error = _write_file(target, buffer.getvalue())
        if not ok:
            log_error("export_users", error)
            return False, error
        log_operation("EXPORT_USERS", _operator(), f"{len(users)} users exported to {target}")
        return True, f"Exported {len(users)} users (passwords excluded) to {target}."

    def _export_books(self, path, fmt):
        books = [_book_row(book) for book in book_service.get_all_books()]
        if fmt == "json":
            text = json.dumps(books, ensure_ascii=False, indent=2)
        else:
            buffer = io.StringIO()
            writer = csv.DictWriter(buffer, fieldnames=BOOK_EXPORT_COLUMNS)
            writer.writeheader()
            writer.writerows(books)
            text = buffer.getvalue()
        ok, error = _write_file(path, text)
        if not ok:
            log_error("export_books", error)
            return False, error
        log_operation("EXPORT_BOOKS", _operator(), f"{len(books)} books exported to {path}")
        return True, f"Exported {len(books)} books to {path}."

    def export_books_json(self, path=None):
        return self._export_books(path or _default_path("books", "json"), "json")

    def export_books_csv(self, path=None):
        return self._export_books(path or _default_path("books", "csv"), "csv")

    # ---- import -------------------------------------------------------------
    def import_books(self, path):
        """Import books from a .json or .csv file. Returns (any_added, summary)."""
        records, error = _load_records(path, "books")
        if error:
            return False, error
        added, errors = 0, []
        for index, raw in enumerate(records, start=1):
            rec = _normalize(raw, BOOK_FIELDS)
            ok, message = book_service.add_book(
                book_name=_text(rec.get("book_name")),
                book_id=_text(rec.get("book_id")),
                auth=_text(rec.get("author")),
                category=_text(rec.get("category")) or None,
                publisher=_text(rec.get("publisher")) or None,
                publish_time=_text(rec.get("publish_time")) or None,
                num_storage=_text(rec.get("num_storage")) or "0",
            )
            if ok:
                added += 1
            else:
                errors.append(f"record {index}: {message}")
        summary = f"Import finished: {added} added, {len(errors)} failed."
        if errors:
            summary += " First errors: " + "; ".join(errors[:5])
        log_operation("IMPORT_BOOKS", _operator(), summary)
        return added > 0, summary

    def import_users(self, path):
        """Import users from a .json or .csv file. Passwords in the file are plaintext.

        Returns (any_added, summary).
        """
        records, error = _load_records(path, "users")
        if error:
            return False, error
        added, errors = 0, []
        for index, raw in enumerate(records, start=1):
            rec = _normalize(raw, USER_FIELDS)
            sid = _text(rec.get("student_id"))
            ok, message = user_service.register_user(
                sid,
                _text(rec.get("name")),
                _text(rec.get("password")),
                _text(rec.get("tel")) or None,
            )
            if not ok:
                errors.append(f"record {index}: {message}")
                continue
            if _text(rec.get("is_admin")).lower() in TRUE_VALUES:
                role_ok, role_msg = user_service.set_user_role(sid, True)
                if not role_ok:
                    errors.append(f"record {index}: {role_msg}")
            added += 1
        summary = f"Import finished: {added} added, {len(errors)} failed."
        if errors:
            summary += " First errors: " + "; ".join(errors[:5])
        log_operation("IMPORT_USERS", _operator(), summary)
        return added > 0, summary


import_export_service = ImportExportService()
