"""Import and export of user and book data in JSON and CSV formats."""
import csv
import json
import os

from config.settings import FILE_PATHS
from services.auth_service import operator_id
from services.book_service import book_service
from services.user_service import user_service
from utils.logger import log_error, log_operation

BOOK_EXPORT_FIELDS = [
    "BookName", "BookId", "Auth", "Category", "Publisher",
    "PublishTime", "NumStorage", "NumCanBorrow", "NumBookinged",
]
USER_EXPORT_FIELDS = ["StudentId", "Name", "IsAdmin", "tel", "CreateTime", "UpdateTime"]

BOOK_ALIASES = {
    "BookName": ("BookName", "book_name", "title", "name"),
    "BookId": ("BookId", "book_id", "bookId", "id", "isbn"),
    "Auth": ("Auth", "author", "auth"),
    "Category": ("Category", "category"),
    "Publisher": ("Publisher", "publisher"),
    "PublishTime": ("PublishTime", "publish_time", "publishTime", "publication_date"),
    "NumStorage": ("NumStorage", "num_storage", "stock", "stock_quantity"),
}
USER_ALIASES = {
    "StudentId": ("StudentId", "student_id", "studentId", "id"),
    "Name": ("Name", "name"),
    "Password": ("Password", "password"),
    "IsAdmin": ("IsAdmin", "is_admin", "isAdmin"),
    "tel": ("tel", "contact", "Contact", "phone"),
}


def _pick(record, aliases):
    """Return the first non-empty value among the alias keys, as a stripped string."""
    for key in aliases:
        value = record.get(key)
        if value is None:
            continue
        text = str(value).strip()
        if text:
            return text
    return ""


def _is_admin_flag(text):
    return text.strip().lower() in ("1", "true", "yes", "y", "admin", "administrator")


def _with_extension(path, default_ext):
    if not os.path.splitext(path)[1]:
        return path + default_ext
    return path


class DataIOService:
    """Exports user (CSV/JSON) and book (JSON/CSV) data; imports JSON/CSV files."""

    # ----- reading / writing ----------------------------------------
    @staticmethod
    def _read_records(file_path):
        """Return (records, error_message). records is None on failure."""
        ext = os.path.splitext(file_path)[1].lower()
        if ext not in (".json", ".csv"):
            return None, "Unsupported file format. Use a .json or .csv file."
        if not os.path.exists(file_path):
            return None, f"File not found: {file_path}"
        try:
            with open(file_path, "r", encoding="utf-8-sig", newline="") as fh:
                if ext == ".json":
                    data = json.load(fh)
                    if isinstance(data, dict):
                        data = data["records"] if isinstance(data.get("records"), list) else [data]
                    if not isinstance(data, list):
                        return None, "JSON file must contain a list of records."
                    records = [item for item in data if isinstance(item, dict)]
                else:
                    records = [dict(row) for row in csv.DictReader(fh)]
            return records, ""
        except PermissionError:
            return None, f"Permission denied when reading '{file_path}'."
        except json.JSONDecodeError as exc:
            return None, f"Invalid JSON file: {exc}"
        except (OSError, UnicodeDecodeError, csv.Error) as exc:
            log_error("data import", str(exc))
            return None, f"Could not read file: {exc}"

    @staticmethod
    def _write_records(file_path, fields, records):
        ext = os.path.splitext(file_path)[1].lower()
        if ext not in (".json", ".csv"):
            return False, "Unsupported file format. Use .json or .csv."
        try:
            os.makedirs(os.path.dirname(os.path.abspath(file_path)), exist_ok=True)
            if ext == ".json":
                with open(file_path, "w", encoding="utf-8") as fh:
                    json.dump(records, fh, ensure_ascii=False, indent=2)
            else:
                with open(file_path, "w", encoding="utf-8-sig", newline="") as fh:
                    writer = csv.DictWriter(fh, fieldnames=fields)
                    writer.writeheader()
                    writer.writerows(records)
        except PermissionError:
            return False, f"Permission denied when writing '{file_path}'."
        except OSError as exc:
            log_error("data export", str(exc))
            return False, f"Could not write file: {exc}"
        return True, f"Exported {len(records)} record(s) to {file_path}."

    # ----- export ----------------------------------------------------
    def export_users(self, file_path=None):
        """Export users (no password hashes). Default: data/export/users.csv."""
        path = _with_extension(file_path or os.path.join(FILE_PATHS["export_dir"], "users.csv"), ".csv")
        records = [
            {
                "StudentId": u.student_id,
                "Name": u.name,
                "IsAdmin": u.is_admin,
                "tel": u.tel or "",
                "CreateTime": u.create_time or "",
                "UpdateTime": u.update_time or "",
            }
            for u in user_service.get_all_users()
        ]
        ok, msg = self._write_records(path, USER_EXPORT_FIELDS, records)
        if ok:
            log_operation("export data", operator_id(), f"users exported to {path}")
        return ok, msg

    def export_books(self, file_path=None):
        """Export books. Default: data/export/books.json."""
        path = _with_extension(file_path or os.path.join(FILE_PATHS["export_dir"], "books.json"), ".json")
        records = [
            {
                "BookName": b.book_name,
                "BookId": b.book_id,
                "Auth": b.author,
                "Category": b.category or "",
                "Publisher": b.publisher or "",
                "PublishTime": b.publish_time or "",
                "NumStorage": b.num_storage,
                "NumCanBorrow": b.num_can_borrow,
                "NumBookinged": b.num_booked,
            }
            for b in book_service.get_all_books()
        ]
        ok, msg = self._write_records(path, BOOK_EXPORT_FIELDS, records)
        if ok:
            log_operation("export data", operator_id(), f"books exported to {path}")
        return ok, msg

    # ----- import ----------------------------------------------------
    def import_books(self, file_path):
        """Import books from a JSON or CSV file. Returns (success, summary)."""
        records, error = self._read_records(file_path)
        if records is None:
            return False, error
        added, failures = 0, []
        for index, record in enumerate(records, start=1):
            ok, msg = book_service.add_book(
                _pick(record, BOOK_ALIASES["BookName"]),
                _pick(record, BOOK_ALIASES["BookId"]),
                _pick(record, BOOK_ALIASES["Auth"]),
                _pick(record, BOOK_ALIASES["Category"]) or None,
                _pick(record, BOOK_ALIASES["Publisher"]) or None,
                _pick(record, BOOK_ALIASES["PublishTime"]) or None,
                _pick(record, BOOK_ALIASES["NumStorage"]) or "0",
            )
            if ok:
                added += 1
            else:
                failures.append(f"record {index}: {msg}")
        summary = f"Imported {added} book(s); {len(failures)} record(s) rejected."
        for line in failures[:10]:
            summary += f"\n    {line}"
        if len(failures) > 10:
            summary += f"\n    ... and {len(failures) - 10} more."
        log_operation("import data", operator_id(), f"books from {file_path}: added={added}")
        return True, summary

    def import_users(self, file_path):
        """Import users from a JSON or CSV file (passwords in plain text, hashed on import)."""
        records, error = self._read_records(file_path)
        if records is None:
            return False, error
        added, failures = 0, []
        for index, record in enumerate(records, start=1):
            sid = _pick(record, USER_ALIASES["StudentId"])
            ok, msg = user_service.register_user(
                sid,
                _pick(record, USER_ALIASES["Name"]),
                _pick(record, USER_ALIASES["Password"]),
                _pick(record, USER_ALIASES["tel"]) or None,
            )
            if not ok:
                failures.append(f"record {index}: {msg}")
                continue
            added += 1
            if _is_admin_flag(_pick(record, USER_ALIASES["IsAdmin"])):
                user_service.set_admin(sid, True)
        summary = f"Imported {added} user(s); {len(failures)} record(s) rejected."
        for line in failures[:10]:
            summary += f"\n    {line}"
        if len(failures) > 10:
            summary += f"\n    ... and {len(failures) - 10} more."
        log_operation("import data", operator_id(), f"users from {file_path}: added={added}")
        return True, summary


data_io_service = DataIOService()
