"""Import and export of user and book data (JSON and CSV)."""
import csv
import json
import os

from services.book_service import book_service
from services.user_service import user_service
from utils.logger import log_error, log_operation

USER_EXPORT_FIELDS = ["StudentId", "Name", "IsAdmin", "tel", "CreateTime", "UpdateTime"]
BOOK_EXPORT_FIELDS = [
    "BookName", "BookId", "Auth", "Category", "Publisher", "PublishTime",
    "NumStorage", "NumCanBorrow", "NumBookinged",
]


def _normalize_key(key):
    return str(key).strip().lower().replace("_", "").replace(" ", "").replace("-", "")


def _pick(record, *aliases):
    """Return the first non-empty value among aliases (case/underscore insensitive)."""
    normalized = {_normalize_key(k): v for k, v in record.items() if k is not None}
    for alias in aliases:
        value = normalized.get(alias)
        if value is not None and str(value).strip() != "":
            return str(value).strip()
    return ""


def _file_error(operation, exc):
    log_error(operation, str(exc))
    if isinstance(exc, FileNotFoundError):
        return "File or directory not found."
    if isinstance(exc, PermissionError):
        return "Permission denied for this file."
    return "File operation failed. Check the log for details."


class DataIOService:
    # ----- export ----------------------------------------------------------
    def export_users_csv(self, path):
        """Export user data as CSV (password hashes are never exported)."""
        try:
            users = user_service.get_all_users()
            directory = os.path.dirname(os.path.abspath(path))
            os.makedirs(directory, exist_ok=True)
            with open(path, "w", newline="", encoding="utf-8-sig") as handle:
                writer = csv.DictWriter(handle, fieldnames=USER_EXPORT_FIELDS, extrasaction="ignore")
                writer.writeheader()
                writer.writerows(users)
        except (OSError, ValueError) as exc:
            return False, _file_error("export_users_csv", exc)
        log_operation("export_users", "admin", f"{len(users)} users to {path}")
        return True, f"Exported {len(users)} user(s) to {path}. Passwords are not exported."

    def export_books_json(self, path):
        """Export book data as JSON."""
        try:
            books = book_service.list_all_books()
            directory = os.path.dirname(os.path.abspath(path))
            os.makedirs(directory, exist_ok=True)
            with open(path, "w", encoding="utf-8") as handle:
                json.dump({"books": books}, handle, indent=2, ensure_ascii=False, default=str)
        except (OSError, ValueError, TypeError) as exc:
            return False, _file_error("export_books_json", exc)
        log_operation("export_books", "admin", f"{len(books)} books to {path}")
        return True, f"Exported {len(books)} book(s) to {path}."

    # ----- import ----------------------------------------------------------
    def _read_records(self, path):
        ext = os.path.splitext(path)[1].lower()
        if ext == ".json":
            with open(path, encoding="utf-8-sig") as handle:
                data = json.load(handle)
            if isinstance(data, dict):
                listed = next(
                    (data[key] for key in ("books", "users", "data", "records")
                     if isinstance(data.get(key), list)),
                    None,
                )
                if listed is None:
                    raise ValueError("JSON file must contain a list of records.")
                data = listed
            if not isinstance(data, list):
                raise ValueError("JSON file must contain a list of records.")
            return [r for r in data if isinstance(r, dict)]
        if ext == ".csv":
            with open(path, newline="", encoding="utf-8-sig") as handle:
                return list(csv.DictReader(handle))
        raise ValueError("Unsupported file type. Use a .json or .csv file.")

    def _summarize(self, kind, added, failed, errors):
        text = f"Import of {kind} finished: {added} added, {failed} skipped/failed."
        if errors:
            text += "\nFirst problems:\n  " + "\n  ".join(errors[:5])
        return text

    def import_books_file(self, path):
        """Import books from a JSON or CSV file. Returns (success, summary)."""
        try:
            records = self._read_records(path)
        except (OSError, ValueError) as exc:
            return False, _file_error("import_books", exc) if isinstance(exc, OSError) else str(exc)
        added, failed, errors = 0, 0, []
        for index, rec in enumerate(records, start=1):
            ok, msg = book_service.add_book(
                _pick(rec, "bookname", "title", "name"),
                _pick(rec, "bookid", "id", "isbn"),
                _pick(rec, "auth", "author"),
                _pick(rec, "category") or None,
                _pick(rec, "publisher") or None,
                _pick(rec, "publishtime", "publishdate") or None,
                _pick(rec, "numstorage", "stock", "quantity") or 0,
            )
            if ok:
                added += 1
            else:
                failed += 1
                errors.append(f"record {index}: {msg}")
        log_operation("import_books", "admin", f"file={path} added={added} failed={failed}")
        return True, self._summarize("books", added, failed, errors)

    def import_users_file(self, path):
        """Import users from a JSON or CSV file. Imported users are regular users."""
        try:
            records = self._read_records(path)
        except (OSError, ValueError) as exc:
            return False, _file_error("import_users", exc) if isinstance(exc, OSError) else str(exc)
        added, failed, errors = 0, 0, []
        for index, rec in enumerate(records, start=1):
            ok, msg = user_service.register_user(
                _pick(rec, "studentid", "id", "student_id"),
                _pick(rec, "name"),
                _pick(rec, "password"),
                _pick(rec, "tel", "contact", "phone") or None,
            )
            if ok:
                added += 1
            else:
                failed += 1
                errors.append(f"record {index}: {msg}")
        log_operation("import_users", "admin", f"file={path} added={added} failed={failed}")
        return True, self._summarize("users", added, failed, errors)


data_io_service = DataIOService()
