"""JSON and CSV import/export of user and book data."""
import csv
import json
import os
from datetime import datetime

from config.settings import FILE_PATHS
from services.auth_service import auth_service
from services.book_service import book_service
from services.user_service import user_service
from utils.logger import log_error, log_operation
from utils.validators import clean_text

BOOK_FIELDS = ["BookName", "BookId", "Auth", "Category", "Publisher", "PublishTime", "NumStorage"]
USER_EXPORT_FIELDS = ["StudentId", "Name", "IsAdmin", "tel", "CreateTime"]

BOOK_ALIASES = {
    "bookname": "book_name", "title": "book_name",
    "bookid": "book_id", "id": "book_id",
    "auth": "auth", "author": "auth",
    "category": "category",
    "publisher": "publisher",
    "publishtime": "publish_time",
    "numstorage": "num_storage", "stock": "num_storage", "quantity": "num_storage",
}

USER_ALIASES = {
    "studentid": "student_id", "id": "student_id",
    "name": "name",
    "password": "password",
    "tel": "tel", "contact": "tel", "phone": "tel", "email": "tel",
}


def _norm_key(key):
    return str(key).strip().lower().replace(" ", "").replace("_", "")


def _read_records(path, aliases):
    """Read JSON or CSV records and map keys through aliases. Returns list or None."""
    ext = os.path.splitext(str(path))[1].lower()
    try:
        with open(path, encoding="utf-8-sig", newline="") as handle:
            if ext == ".json":
                data = json.load(handle)
                if isinstance(data, dict):
                    data = next((value for value in data.values() if isinstance(value, list)), [])
            elif ext == ".csv":
                data = list(csv.DictReader(handle))
            else:
                log_error("import", f"Unsupported file type '{ext or 'none'}'")
                return None
    except FileNotFoundError:
        log_error("import", f"File not found: {path}")
        return None
    except PermissionError:
        log_error("import", f"Permission denied: {path}")
        return None
    except OSError as exc:
        log_error("import", f"Cannot read {path}: {exc}")
        return None
    except (ValueError, csv.Error) as exc:
        log_error("import", f"Malformed file {path}: {exc}")
        return None
    if not isinstance(data, list):
        return None
    records = []
    for item in data:
        if not isinstance(item, dict):
            continue
        normalized = {}
        for key, value in item.items():
            target = aliases.get(_norm_key(key))
            if target:
                normalized[target] = clean_text(value)
        records.append(normalized)
    return records


def _write_json(path, data):
    with open(path, "w", encoding="utf-8") as handle:
        json.dump(data, handle, ensure_ascii=False, indent=2, default=str)


def _write_csv(path, fields, rows):
    with open(path, "w", encoding="utf-8", newline="") as handle:
        writer = csv.DictWriter(handle, fieldnames=fields, extrasaction="ignore")
        writer.writeheader()
        writer.writerows(rows)


def _export_path(prefix, ext):
    os.makedirs(FILE_PATHS["export_dir"], exist_ok=True)
    stamp = datetime.now().strftime("%Y%m%d_%H%M%S")
    return os.path.join(FILE_PATHS["export_dir"], f"{prefix}_{stamp}.{ext}")


class DataIOService:
    """Exports and imports user and book data."""

    def _summarize(self, kind, imported, total, failures):
        message = f"Imported {imported} of {total} {kind} record(s)."
        if failures:
            message += " Skipped: " + "; ".join(failures[:5])
            if len(failures) > 5:
                message += " ..."
        return imported > 0, message

    def _export(self, rows, fields, prefix, fmt, path=None):
        target = path or _export_path(prefix, fmt)
        try:
            os.makedirs(os.path.dirname(os.path.abspath(target)), exist_ok=True)
            if fmt == "json":
                _write_json(target, [{f: r.get(f) for f in fields} for r in rows])
            else:
                _write_csv(target, fields, rows)
        except (OSError, TypeError, ValueError) as exc:
            log_error("export", f"{target}: {exc}")
            return None
        log_operation("export_data", auth_service.actor_id(),
                      f"Exported {len(rows)} {prefix} record(s) to {target}")
        return target

    def export_users_csv(self, path=None):
        """Export users (without password hashes) to CSV. Returns the file path or None."""
        return self._export(user_service.get_all_users(), USER_EXPORT_FIELDS, "users", "csv", path)

    def export_users_json(self, path=None):
        """Export users (without password hashes) to JSON. Returns the file path or None."""
        return self._export(user_service.get_all_users(), USER_EXPORT_FIELDS, "users", "json", path)

    def export_books_json(self, path=None):
        """Export books to JSON. Returns the file path or None."""
        return self._export(book_service.get_all_books(), BOOK_FIELDS, "books", "json", path)

    def export_books_csv(self, path=None):
        """Export books to CSV. Returns the file path or None."""
        return self._export(book_service.get_all_books(), BOOK_FIELDS, "books", "csv", path)

    def import_books(self, path):
        """Import books from a JSON or CSV file. Returns (success, message)."""
        records = _read_records(path, BOOK_ALIASES)
        if records is None:
            return False, "Could not read the file. Check the path, permissions and format (JSON or CSV)."
        if not records:
            return False, "The file contains no book records."
        imported, failures = 0, []
        for rec in records:
            ok, message = book_service.add_book(
                rec.get("book_name", ""),
                rec.get("book_id", ""),
                rec.get("auth", ""),
                rec.get("category") or None,
                rec.get("publisher") or None,
                rec.get("publish_time") or None,
                rec.get("num_storage") or 0,
            )
            if ok:
                imported += 1
            else:
                failures.append(f"{rec.get('book_id') or '?'}: {message}")
        log_operation("import_data", auth_service.actor_id(),
                      f"Imported {imported} book(s) from {path}")
        return self._summarize("book", imported, len(records), failures)

    def import_users(self, path):
        """Import users from a JSON or CSV file. Passwords in the file are plain text and are hashed."""
        records = _read_records(path, USER_ALIASES)
        if records is None:
            return False, "Could not read the file. Check the path, permissions and format (JSON or CSV)."
        if not records:
            return False, "The file contains no user records."
        imported, failures = 0, []
        for rec in records:
            ok, message = user_service.register_user(
                rec.get("student_id", ""),
                rec.get("name", ""),
                rec.get("password", ""),
                rec.get("tel") or None,
            )
            if ok:
                imported += 1
            else:
                failures.append(f"{rec.get('student_id') or '?'}: {message}")
        log_operation("import_data", auth_service.actor_id(),
                      f"Imported {imported} user(s) from {path}")
        return self._summarize("user", imported, len(records), failures)


data_io_service = DataIOService()
