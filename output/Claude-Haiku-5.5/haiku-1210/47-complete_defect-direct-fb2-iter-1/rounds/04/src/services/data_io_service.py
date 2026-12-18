"""Import and export of user and book data in JSON and CSV formats."""
import csv
import json
import os
import re
from datetime import datetime

from config.settings import FILE_PATHS
from services.book_service import book_service
from services.user_service import user_service
from utils.database import DatabaseError
from utils.logger import log_error, log_operation

USER_EXPORT_FIELDS = ["StudentId", "Name", "IsAdmin", "tel", "CreateTime", "UpdateTime"]


def _to_text(value):
    if value is None:
        return ""
    if isinstance(value, float) and value.is_integer():
        return str(int(value))
    return str(value).strip()


def _normalise_key(key):
    return re.sub(r"[\s_\-]", "", str(key)).lower()


def _normalise_record(record):
    return {_normalise_key(k): _to_text(v) for k, v in record.items() if k is not None}


def _pick(row, *names):
    for name in names:
        if row.get(name):
            return row[name]
    return ""


def _truthy(value):
    return str(value).strip().lower() in ("1", "true", "yes", "y", "t", "admin")


def _default_path(name):
    os.makedirs(FILE_PATHS["export_dir"], exist_ok=True)
    stamp = datetime.now().strftime("%Y%m%d_%H%M%S")
    return os.path.join(FILE_PATHS["export_dir"], f"{name}_{stamp}")


class DataIOService:
    """Batch import/export helpers. Every method returns a result instead of raising."""

    # ----- export ----------------------------------------------------------
    def export_users_csv(self, path=None):
        """Export user data (without passwords) as CSV. Returns the file path or None."""
        target = path or _default_path("users") + ".csv"
        try:
            users = user_service.get_all_users()
            os.makedirs(os.path.dirname(os.path.abspath(target)), exist_ok=True)
            with open(target, "w", newline="", encoding="utf-8") as handle:
                writer = csv.DictWriter(handle, fieldnames=USER_EXPORT_FIELDS, extrasaction="ignore")
                writer.writeheader()
                for user in users:
                    writer.writerow(user)
            log_operation("export_users", "system", f"path={target} count={len(users)}")
            return target
        except (OSError, DatabaseError) as exc:
            log_error("export_users_csv", str(exc))
            return None

    def export_books_json(self, path=None):
        """Export book data as JSON. Returns the file path or None."""
        target = path or _default_path("books") + ".json"
        try:
            books = book_service.get_all_books()
            os.makedirs(os.path.dirname(os.path.abspath(target)), exist_ok=True)
            with open(target, "w", encoding="utf-8") as handle:
                json.dump(books, handle, ensure_ascii=False, indent=2, default=str)
            log_operation("export_books", "system", f"path={target} count={len(books)}")
            return target
        except (OSError, DatabaseError) as exc:
            log_error("export_books_json", str(exc))
            return None

    # ----- import ----------------------------------------------------------
    def _read_records(self, path):
        extension = os.path.splitext(path)[1].lower()
        if extension == ".json":
            with open(path, encoding="utf-8") as handle:
                data = json.load(handle)
            if isinstance(data, dict):
                data = next((value for value in data.values() if isinstance(value, list)), [data])
            if not isinstance(data, list):
                raise ValueError("JSON content must be a list of records.")
            return [_normalise_record(item) for item in data if isinstance(item, dict)]
        if extension == ".csv":
            with open(path, newline="", encoding="utf-8-sig") as handle:
                return [_normalise_record(row) for row in csv.DictReader(handle)]
        raise ValueError("Unsupported file type. Use a .json or .csv file.")

    def _read_or_error(self, path):
        try:
            return self._read_records(path), None
        except FileNotFoundError:
            return None, f"File not found: {path}"
        except PermissionError:
            return None, f"Permission denied while reading: {path}"
        except (OSError, ValueError, csv.Error) as exc:
            log_error("import_read", str(exc))
            return None, f"Cannot read the file: {exc}"

    def import_users(self, path):
        """Import users from JSON or CSV. Returns (success, summary message)."""
        records, error = self._read_or_error(path)
        if error:
            return False, error
        imported, errors = 0, []
        for index, row in enumerate(records, 1):
            ok, msg = user_service.register_user(
                _pick(row, "studentid", "userid", "id"),
                _pick(row, "name"),
                _pick(row, "password", "pwd"),
                _pick(row, "tel", "contact", "phone", "email") or None,
            )
            if not ok:
                errors.append(f"record {index}: {msg}")
                continue
            if _truthy(_pick(row, "isadmin", "admin", "role")):
                user_service.set_admin_role(_pick(row, "studentid", "userid", "id"), True)
            imported += 1
        return True, self._summary("users", imported, errors)

    def import_books(self, path):
        """Import books from JSON or CSV. Returns (success, summary message)."""
        records, error = self._read_or_error(path)
        if error:
            return False, error
        imported, errors = 0, []
        for index, row in enumerate(records, 1):
            ok, msg = book_service.add_book(
                _pick(row, "bookname", "title", "name"),
                _pick(row, "bookid", "isbn", "id"),
                _pick(row, "auth", "author"),
                _pick(row, "category") or None,
                _pick(row, "publisher") or None,
                _pick(row, "publishtime", "publishdate", "date") or None,
                _pick(row, "numstorage", "stock", "quantity") or 0,
            )
            if not ok:
                errors.append(f"record {index}: {msg}")
                continue
            imported += 1
        return True, self._summary("books", imported, errors)

    @staticmethod
    def _summary(kind, imported, errors):
        text = f"Imported {imported} {kind}; skipped {len(errors)}."
        if errors:
            text += " First problems: " + " | ".join(errors[:5])
        log_operation("import", "system", text)
        return text


data_io_service = DataIOService()
