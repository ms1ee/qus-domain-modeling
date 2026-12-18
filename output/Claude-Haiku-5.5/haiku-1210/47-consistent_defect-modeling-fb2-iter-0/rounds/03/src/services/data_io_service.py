"""Batch import and export of user and book data in JSON and CSV formats."""
import csv
import json
import os
import re

from services.book_service import book_service
from services.user_service import user_service
from utils.logger import log_error, log_operation

USER_EXPORT_COLUMNS = ["StudentId", "Name", "IsAdmin", "tel", "CreateTime"]
BOOK_EXPORT_COLUMNS = ["BookName", "BookId", "Auth", "Category", "Publisher",
                       "PublishTime", "NumStorage", "NumCanBorrow", "NumBookinged"]

USER_ALIASES = {
    "studentid": "student_id",
    "name": "name",
    "password": "password",
    "tel": "tel",
    "contact": "tel",
    "isadmin": "is_admin",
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
    "numstorage": "num_storage",
    "stock": "num_storage",
}


def _normalise_key(key):
    return re.sub(r"[^a-z]", "", str(key).lower())


def _map_record(record, aliases):
    mapped = {}
    for key, value in record.items():
        target = aliases.get(_normalise_key(key))
        if target:
            mapped[target] = value
    return mapped


def _text_of(value, strip=True):
    if value is None:
        return ""
    text = str(value)
    return text.strip() if strip else text


def _optional_text(value):
    text = _text_of(value)
    return text or None


def _is_truthy(value):
    return _text_of(value).lower() in ("1", "true", "yes", "y")


def _choose_format(file_path, fmt=None):
    if fmt:
        chosen = fmt.lower().lstrip(".")
        return chosen if chosen in ("json", "csv") else None
    lower = file_path.lower()
    if lower.endswith(".json"):
        return "json"
    if lower.endswith(".csv"):
        return "csv"
    return None


def _load_records(file_path):
    """Read records from a JSON or CSV file. Returns (records, error_message)."""
    try:
        lower = file_path.lower()
        if lower.endswith(".json"):
            with open(file_path, "r", encoding="utf-8") as handle:
                data = json.load(handle)
            if isinstance(data, dict):
                for key in ("users", "books", "records", "data"):
                    if isinstance(data.get(key), list):
                        data = data[key]
                        break
            if not isinstance(data, list):
                return None, "The JSON file must contain a list of records."
            return [item for item in data if isinstance(item, dict)], None
        if lower.endswith(".csv"):
            with open(file_path, "r", encoding="utf-8-sig", newline="") as handle:
                return list(csv.DictReader(handle)), None
        return None, "Unsupported file type. Please use a .json or .csv file."
    except FileNotFoundError:
        return None, f"File not found: {file_path}"
    except PermissionError:
        return None, "Permission denied while reading the file."
    except OSError:
        return None, "Unable to read the file."
    except (ValueError, csv.Error) as exc:
        return None, f"Malformed file content: {exc}"


def _summary(kind, added, skipped, problems):
    text = f"Imported {added} {kind}, skipped {skipped}."
    if problems:
        text += " Issues: " + "; ".join(problems[:3])
    return text


class DataIOService:
    """Exports and imports users and books."""

    def export_users(self, file_path, fmt=None):
        rows = [{
            "StudentId": user.student_id,
            "Name": user.name,
            "IsAdmin": user.is_admin,
            "tel": user.tel or "",
            "CreateTime": user.create_time or "",
        } for user in user_service.get_all_users()]
        return self._write(file_path, fmt, USER_EXPORT_COLUMNS, rows, "export_users")

    def export_books(self, file_path, fmt=None):
        rows = [{
            "BookName": book.book_name,
            "BookId": book.book_id,
            "Auth": book.auth,
            "Category": book.category or "",
            "Publisher": book.publisher or "",
            "PublishTime": book.publish_time or "",
            "NumStorage": book.num_storage,
            "NumCanBorrow": book.num_can_borrow,
            "NumBookinged": book.num_booked,
        } for book in book_service.get_all_books()]
        return self._write(file_path, fmt, BOOK_EXPORT_COLUMNS, rows, "export_books")

    def _write(self, file_path, fmt, columns, rows, operation):
        chosen = _choose_format(file_path or "", fmt)
        if chosen is None:
            return False, "Unsupported export format. Use a .csv or .json file name."
        try:
            directory = os.path.dirname(os.path.abspath(file_path))
            os.makedirs(directory, exist_ok=True)
            if chosen == "json":
                with open(file_path, "w", encoding="utf-8") as handle:
                    json.dump(rows, handle, ensure_ascii=False, indent=2)
            else:
                with open(file_path, "w", encoding="utf-8", newline="") as handle:
                    writer = csv.DictWriter(handle, fieldnames=columns)
                    writer.writeheader()
                    writer.writerows(rows)
        except PermissionError:
            log_error(operation, "permission denied")
            return False, "Permission denied: cannot write the export file."
        except OSError as exc:
            log_error(operation, str(exc))
            return False, "Export failed: the file path is invalid or cannot be written."
        log_operation(operation, None, f"exported {len(rows)} records as {chosen}")
        return True, f"Exported {len(rows)} record(s) to {file_path}."

    def import_users(self, file_path):
        records, error = _load_records(file_path or "")
        if error:
            return False, error
        added, skipped, problems = 0, 0, []
        for index, raw in enumerate(records, start=1):
            rec = _map_record(raw, USER_ALIASES)
            student_id = _text_of(rec.get("student_id"))
            ok, message = user_service.register_user(
                student_id,
                _text_of(rec.get("name")),
                _text_of(rec.get("password"), strip=False),
                _optional_text(rec.get("tel")),
            )
            if not ok:
                skipped += 1
                problems.append(f"record {index}: {message}")
                continue
            if _is_truthy(rec.get("is_admin")):
                user_service.set_permission(student_id, True)
            added += 1
        log_operation("import_users", None, f"added={added} skipped={skipped}")
        return True, _summary("user(s)", added, skipped, problems)

    def import_books(self, file_path):
        records, error = _load_records(file_path or "")
        if error:
            return False, error
        added, skipped, problems = 0, 0, []
        for index, raw in enumerate(records, start=1):
            rec = _map_record(raw, BOOK_ALIASES)
            stock = _text_of(rec.get("num_storage")) or "0"
            ok, message = book_service.add_book(
                book_name=_text_of(rec.get("book_name")),
                book_id=_text_of(rec.get("book_id")),
                auth=_text_of(rec.get("auth")),
                category=_optional_text(rec.get("category")),
                publisher=_optional_text(rec.get("publisher")),
                publish_time=_optional_text(rec.get("publish_time")),
                num_storage=stock,
            )
            if not ok:
                skipped += 1
                problems.append(f"record {index}: {message}")
                continue
            added += 1
        log_operation("import_books", None, f"added={added} skipped={skipped}")
        return True, _summary("book(s)", added, skipped, problems)


data_io_service = DataIOService()
