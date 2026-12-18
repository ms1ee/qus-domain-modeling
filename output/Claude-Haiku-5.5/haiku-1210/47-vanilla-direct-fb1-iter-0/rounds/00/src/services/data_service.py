"""Import and export of user and book data in JSON and CSV formats."""

import csv
import json
import os
import re
from datetime import datetime

from config.settings import FILE_PATHS
from services.auth_service import auth_service
from services.book_service import book_service
from services.user_service import user_service
from utils.logger import log_operation
from utils.validators import clean_text

BOOK_ALIASES = {
    "book_name": ["BookName", "book_name", "title", "name"],
    "book_id": ["BookId", "book_id", "id", "isbn"],
    "auth": ["Auth", "author", "auth"],
    "category": ["Category", "category"],
    "publisher": ["Publisher", "publisher"],
    "publish_time": ["PublishTime", "publish_time", "publication_date", "publish_date"],
    "num_storage": ["NumStorage", "num_storage", "stock", "quantity"],
}

USER_ALIASES = {
    "student_id": ["StudentId", "student_id", "id"],
    "name": ["Name", "name"],
    "password": ["Password", "password"],
    "is_admin": ["IsAdmin", "is_admin", "admin"],
    "tel": ["tel", "Tel", "contact"],
}

BOOK_EXPORT_FIELDS = ["BookName", "BookId", "Auth", "Category", "Publisher",
                      "PublishTime", "NumStorage", "NumCanBorrow", "NumBookinged"]


def _actor():
    return auth_service.current_student_id() or "system"


def _default_path(name, extension):
    stamp = datetime.now().strftime("%Y%m%d_%H%M%S")
    return os.path.join(FILE_PATHS["export_dir"], f"{name}_{stamp}.{extension}")


def _read_records(path):
    """Load records from a JSON or CSV file. Raises OSError / ValueError / csv.Error."""
    extension = os.path.splitext(path)[1].lower()
    with open(path, "r", encoding="utf-8-sig", newline="") as handle:
        if extension == ".json":
            data = json.load(handle)
            if isinstance(data, dict):
                for value in data.values():
                    if isinstance(value, list):
                        return value
                raise ValueError("The JSON object does not contain a list of records.")
            if not isinstance(data, list):
                raise ValueError("The JSON file must contain a list of records.")
            return data
        if extension == ".csv":
            return list(csv.DictReader(handle))
    raise ValueError("Unsupported file type. Use a .json or .csv file.")


def _normalize(raw, aliases):
    """Map flexible column names onto canonical field names."""
    result = {}
    if not isinstance(raw, dict):
        return result
    lowered = {str(key).strip().lower(): value for key, value in raw.items()}
    for field, names in aliases.items():
        for name in names:
            value = lowered.get(name.lower())
            if value is not None:
                result[field] = clean_text(value)
                break
    return result


def _write_output(path, writer):
    try:
        os.makedirs(os.path.dirname(os.path.abspath(path)), exist_ok=True)
        with open(path, "w", encoding="utf-8", newline="") as handle:
            writer(handle)
    except PermissionError:
        return False, f"Permission denied when writing '{path}'."
    except OSError as exc:
        return False, f"Unable to write '{path}': {exc}"
    return True, f"Exported to {path}"


class DataService:
    """Batch import/export for users and books."""

    # ----- export ------------------------------------------------------------
    def export_users_csv(self, path=None):
        users = user_service.get_all_users()
        target = path or _default_path("users", "csv")

        def writer(handle):
            csv_writer = csv.writer(handle)
            csv_writer.writerow(["StudentId", "Name", "IsAdmin", "Tel", "CreateTime", "UpdateTime"])
            for user in users:
                csv_writer.writerow([user["StudentId"], user["Name"], user["IsAdmin"],
                                     user.get("tel") or "", user["CreateTime"], user["UpdateTime"]])

        ok, message = _write_output(target, writer)
        if ok:
            log_operation("EXPORT_USERS", _actor(), f"{len(users)} record(s) -> {target}")
        return ok, message

    def export_books_json(self, path=None):
        books = book_service.get_all_books()
        target = path or _default_path("books", "json")
        records = [{field: book[field] for field in BOOK_EXPORT_FIELDS} for book in books]

        def writer(handle):
            json.dump(records, handle, ensure_ascii=False, indent=2, default=str)

        ok, message = _write_output(target, writer)
        if ok:
            log_operation("EXPORT_BOOKS", _actor(), f"{len(records)} record(s) -> {target}")
        return ok, message

    def export_books_csv(self, path=None):
        books = book_service.get_all_books()
        target = path or _default_path("books", "csv")

        def writer(handle):
            csv_writer = csv.writer(handle)
            csv_writer.writerow(BOOK_EXPORT_FIELDS)
            for book in books:
                csv_writer.writerow([book[field] if book[field] is not None else ""
                                     for field in BOOK_EXPORT_FIELDS])

        ok, message = _write_output(target, writer)
        if ok:
            log_operation("EXPORT_BOOKS", _actor(), f"{len(books)} record(s) -> {target}")
        return ok, message

    # ----- import ------------------------------------------------------------
    def import_books(self, path):
        """Import books from JSON or CSV. Returns (success, summary)."""
        try:
            records = _read_records(path)
        except FileNotFoundError:
            return False, f"File not found: {path}"
        except PermissionError:
            return False, f"Permission denied: cannot read '{path}'."
        except (OSError, ValueError, csv.Error) as exc:
            return False, f"Could not read the file: {exc}"
        if not records:
            return False, "The file contains no records."
        added, errors = 0, []
        for index, raw in enumerate(records, start=1):
            rec = _normalize(raw, BOOK_ALIASES)
            ok, message = book_service.add_book(
                rec.get("book_name", ""),
                rec.get("book_id", ""),
                rec.get("auth", ""),
                rec.get("category") or None,
                rec.get("publisher") or None,
                rec.get("publish_time") or None,
                rec.get("num_storage") or "0",
            )
            if ok:
                added += 1
            else:
                errors.append(f"record {index}: {message}")
        summary = f"Imported {added} of {len(records)} book record(s)."
        if errors:
            summary += f" Skipped {len(errors)}: " + "; ".join(errors[:5])
            if len(errors) > 5:
                summary += " ..."
        log_operation("IMPORT_BOOKS", _actor(), summary)
        return added > 0, summary

    def import_users(self, path):
        """Import users from JSON or CSV. Returns (success, summary)."""
        try:
            records = _read_records(path)
        except FileNotFoundError:
            return False, f"File not found: {path}"
        except PermissionError:
            return False, f"Permission denied: cannot read '{path}'."
        except (OSError, ValueError, csv.Error) as exc:
            return False, f"Could not read the file: {exc}"
        if not records:
            return False, "The file contains no records."
        added, errors = 0, []
        for index, raw in enumerate(records, start=1):
            rec = _normalize(raw, USER_ALIASES)
            password = rec.get("password", "")
            is_hash = bool(_HASH.fullmatch(password))
            is_admin = rec.get("is_admin", "0").lower() in ("1", "true", "yes", "y")
            ok, message = user_service.create_user(
                rec.get("student_id", ""),
                rec.get("name", ""),
                password,
                is_admin=is_admin,
                tel=rec.get("tel") or None,
                password_is_hash=is_hash,
            )
            if ok:
                added += 1
            else:
                errors.append(f"record {index}: {message}")
        summary = f"Imported {added} of {len(records)} user record(s)."
        if errors:
            summary += f" Skipped {len(errors)}: " + "; ".join(errors[:5])
            if len(errors) > 5:
                summary += " ..."
        log_operation("IMPORT_USERS", _actor(), summary)
        return added > 0, summary


_HASH = re.compile(r"[0-9a-fA-F]{32}")

data_service = DataService()
