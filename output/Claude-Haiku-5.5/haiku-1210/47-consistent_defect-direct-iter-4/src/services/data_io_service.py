"""Import and export of user and book data in JSON and CSV formats."""
import csv
import json
import os
import re

from config.settings import FILE_PATHS
from services.auth_service import auth_service
from services.book_service import book_service
from services.user_service import user_service
from utils.logger import log_error, log_operation

USER_EXPORT_FIELDS = ["StudentId", "Name", "IsAdmin", "tel", "CreateTime", "UpdateTime"]
BOOK_EXPORT_FIELDS = ["BookName", "BookId", "Auth", "Category", "Publisher", "PublishTime",
                      "NumStorage", "NumCanBorrow", "NumBookinged"]
DEFAULT_USER_EXPORT = os.path.join(FILE_PATHS["export_dir"], "users.csv")
DEFAULT_BOOK_EXPORT = os.path.join(FILE_PATHS["export_dir"], "books.json")
MAX_REPORTED_ERRORS = 5


def _normalise_key(key):
    return re.sub(r"[\s_\-]", "", str(key)).lower()


def _pick(record, *names):
    """Return the first non-empty value among the candidate (normalised) key names."""
    lookup = {_normalise_key(k): v for k, v in record.items()}
    for name in names:
        value = lookup.get(name)
        if value is None:
            continue
        if isinstance(value, float) and value.is_integer():
            value = int(value)
        text = str(value).strip()
        if text:
            return text
    return ""


def _is_truthy(text):
    return text.strip().lower() in ("1", "true", "yes", "y", "admin", "administrator")


class DataIOService:
    """Exports users (CSV or JSON, no passwords) and books (JSON or CSV); imports both."""

    # ----- export ------------------------------------------------------------
    def export_users(self, path=None):
        target = path or DEFAULT_USER_EXPORT
        records = user_service.get_all_users()
        rows = [{field: record.get(field) for field in USER_EXPORT_FIELDS} for record in records]
        return self._write(target, rows, USER_EXPORT_FIELDS, "user")

    def export_books(self, path=None):
        target = path or DEFAULT_BOOK_EXPORT
        records = book_service.get_all_books()
        rows = [{field: record.get(field) for field in BOOK_EXPORT_FIELDS} for record in records]
        return self._write(target, rows, BOOK_EXPORT_FIELDS, "book")

    @staticmethod
    def _write(path, rows, fields, label):
        ext = os.path.splitext(path)[1].lower()
        if ext not in (".csv", ".json"):
            return False, "Unsupported file type. Use a .csv or .json file name."
        try:
            os.makedirs(os.path.dirname(os.path.abspath(path)), exist_ok=True)
            if ext == ".csv":
                with open(path, "w", newline="", encoding="utf-8") as handle:
                    writer = csv.DictWriter(handle, fieldnames=fields)
                    writer.writeheader()
                    writer.writerows(rows)
            else:
                with open(path, "w", encoding="utf-8") as handle:
                    json.dump(rows, handle, ensure_ascii=False, indent=2)
        except OSError as exc:
            log_error("data_export", f"{label}: {exc}")
            return False, f"Export failed: {exc}"
        log_operation("DATA_EXPORT", auth_service.current_operator(),
                      f"exported {len(rows)} {label} record(s) to {path}")
        return True, f"Exported {len(rows)} {label} record(s) to {path}."

    # ----- import ------------------------------------------------------------
    @staticmethod
    def _read(path):
        """Read records from a JSON or CSV file. Returns (records, error_message)."""
        ext = os.path.splitext(path)[1].lower()
        try:
            if ext == ".json":
                with open(path, encoding="utf-8") as handle:
                    data = json.load(handle)
                if isinstance(data, dict):
                    for key in ("users", "books", "records", "data"):
                        if isinstance(data.get(key), list):
                            data = data[key]
                            break
                    else:
                        return None, "JSON file must contain a list of records."
                if not isinstance(data, list):
                    return None, "JSON file must contain a list of records."
                return [item for item in data if isinstance(item, dict)], None
            if ext == ".csv":
                with open(path, newline="", encoding="utf-8-sig") as handle:
                    return list(csv.DictReader(handle)), None
            return None, "Unsupported import format. Use a .json or .csv file."
        except FileNotFoundError:
            return None, f"File not found: {path}"
        except PermissionError:
            return None, f"Permission denied: {path}"
        except json.JSONDecodeError:
            return None, "The file is not valid JSON."
        except (UnicodeDecodeError, csv.Error, OSError) as exc:
            return None, f"Could not read the file: {exc}"

    @staticmethod
    def _summary(label, added, skipped, problems):
        lines = [f"Import of {label} finished: {added} added, {skipped} skipped."]
        for problem in problems[:MAX_REPORTED_ERRORS]:
            lines.append(f"  - {problem}")
        if len(problems) > MAX_REPORTED_ERRORS:
            lines.append(f"  ... and {len(problems) - MAX_REPORTED_ERRORS} more problem(s).")
        return "\n".join(lines)

    def import_users(self, path):
        records, error = self._read(path)
        if error:
            return False, error
        added, skipped, problems = 0, 0, []
        for index, record in enumerate(records, start=1):
            sid = _pick(record, "studentid", "id", "userid")
            name = _pick(record, "name")
            password = _pick(record, "password")
            tel = _pick(record, "tel", "contact", "phone")
            is_admin = _is_truthy(_pick(record, "isadmin", "admin", "role"))
            ok, msg = user_service.create_user(sid, name, password, tel or None, is_admin)
            if ok:
                added += 1
            else:
                skipped += 1
                problems.append(f"record {index} ({sid or '?'}): {msg}")
        log_operation("DATA_IMPORT", auth_service.current_operator(),
                      f"users added={added} skipped={skipped} from {path}")
        return True, self._summary("users", added, skipped, problems)

    def import_books(self, path):
        records, error = self._read(path)
        if error:
            return False, error
        added, skipped, problems = 0, 0, []
        for index, record in enumerate(records, start=1):
            bid = _pick(record, "bookid", "isbn", "id")
            ok, msg = book_service.add_book(
                _pick(record, "bookname", "title"),
                bid,
                _pick(record, "auth", "author"),
                _pick(record, "category") or None,
                _pick(record, "publisher") or None,
                _pick(record, "publishtime", "publishdate") or None,
                _pick(record, "numstorage", "stock", "quantity", "copies") or "0",
            )
            if ok:
                added += 1
            else:
                skipped += 1
                problems.append(f"record {index} ({bid or '?'}): {msg}")
        log_operation("DATA_IMPORT", auth_service.current_operator(),
                      f"books added={added} skipped={skipped} from {path}")
        return True, self._summary("books", added, skipped, problems)


data_io_service = DataIOService()
