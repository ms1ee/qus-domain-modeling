"""Data import/export in JSON and CSV formats."""
import csv
import json
import os

from config.settings import FILE_PATHS
from services.book_service import book_service
from services.user_service import user_service
from utils.logger import log_error, log_operation

USER_EXPORT_FIELDS = ["student_id", "name", "is_admin", "tel", "create_time"]
BOOK_EXPORT_FIELDS = ["book_id", "book_name", "author", "category", "publisher",
                      "publish_time", "num_storage", "num_can_borrow", "num_booked"]


def _pick(record, *keys):
    """Return the first non-empty value among keys as a stripped string."""
    for key in keys:
        if key in record and record[key] is not None:
            return str(record[key]).strip()
    return ""


def _book_to_dict(book):
    return {
        "book_id": book.bookId,
        "book_name": book.bookName,
        "author": book.author,
        "category": book.category or "",
        "publisher": book.publisher or "",
        "publish_time": book.publishTime.isoformat() if book.publishTime else "",
        "num_storage": book.numStorage,
        "num_can_borrow": book.numCanBorrow,
        "num_booked": book.numBooked,
    }


class DataIOService:
    """Exports user/book data and imports books or users from JSON/CSV files."""

    def _target(self, path, default_name):
        if path:
            return path
        return os.path.join(FILE_PATHS["export_dir"], default_name)

    def _prepare(self, target):
        directory = os.path.dirname(os.path.abspath(target))
        os.makedirs(directory, exist_ok=True)

    def export_users_csv(self, path=None):
        """Export users to CSV (password hashes are intentionally excluded)."""
        try:
            target = self._target(path, "users.csv")
            self._prepare(target)
            with open(target, "w", newline="", encoding="utf-8") as handle:
                writer = csv.writer(handle)
                writer.writerow(USER_EXPORT_FIELDS)
                for user in user_service.get_all_users():
                    writer.writerow([user.studentId, user.name, user.isAdmin,
                                     user.tel or "", user.createTime or ""])
        except (OSError, csv.Error) as exc:
            log_error("EXPORT_USERS", f"{exc}")
            return None
        log_operation("EXPORT", "system", f"users exported to {target}")
        return target

    def export_books_json(self, path=None):
        """Export book data as JSON."""
        try:
            target = self._target(path, "books.json")
            self._prepare(target)
            data = [_book_to_dict(book) for book in book_service.get_all_books()]
            with open(target, "w", encoding="utf-8") as handle:
                json.dump(data, handle, ensure_ascii=False, indent=2)
        except (OSError, TypeError, ValueError) as exc:
            log_error("EXPORT_BOOKS", f"{exc}")
            return None
        log_operation("EXPORT", "system", f"books exported to {target}")
        return target

    def export_books_csv(self, path=None):
        """Export book data as CSV."""
        try:
            target = self._target(path, "books.csv")
            self._prepare(target)
            with open(target, "w", newline="", encoding="utf-8") as handle:
                writer = csv.DictWriter(handle, fieldnames=BOOK_EXPORT_FIELDS)
                writer.writeheader()
                for book in book_service.get_all_books():
                    writer.writerow(_book_to_dict(book))
        except (OSError, csv.Error) as exc:
            log_error("EXPORT_BOOKS", f"{exc}")
            return None
        log_operation("EXPORT", "system", f"books exported to {target}")
        return target

    def _read_records(self, path):
        """Read JSON or CSV records. Returns a list of dicts, or None on failure."""
        if not path:
            return None
        try:
            extension = os.path.splitext(path)[1].lower()
            if extension == ".json":
                with open(path, encoding="utf-8") as handle:
                    data = json.load(handle)
                if isinstance(data, dict):
                    data = data.get("books") or data.get("users") or data.get("items") or []
                if not isinstance(data, list):
                    return None
                return [dict(item) for item in data if isinstance(item, dict)]
            if extension == ".csv":
                with open(path, newline="", encoding="utf-8-sig") as handle:
                    return list(csv.DictReader(handle))
            return None
        except (OSError, json.JSONDecodeError, csv.Error, UnicodeDecodeError, ValueError) as exc:
            log_error("IMPORT", f"could not read {path}: {exc}")
            return None

    def import_books(self, path):
        """Import books from a JSON or CSV file. Returns (bool, summary)."""
        records = self._read_records(path)
        if records is None:
            return False, "Could not read the file. Check the path and format (JSON or CSV)."
        added, failures = 0, []
        for index, record in enumerate(records, start=1):
            ok, message = book_service.add_book(
                book_name=_pick(record, "book_name", "BookName", "title", "name"),
                book_id=_pick(record, "book_id", "BookId", "id", "isbn"),
                auth=_pick(record, "author", "Auth", "auth"),
                category=_pick(record, "category", "Category") or None,
                publisher=_pick(record, "publisher", "Publisher") or None,
                publish_time=_pick(record, "publish_time", "PublishTime") or None,
                num_storage=_pick(record, "num_storage", "NumStorage", "stock") or 0,
            )
            if ok:
                added += 1
            else:
                failures.append(f"row {index}: {message}")
        summary = f"Imported {added} of {len(records)} books."
        if failures:
            summary += " Failed rows: " + "; ".join(failures[:10])
            if len(failures) > 10:
                summary += f" (and {len(failures) - 10} more)"
        log_operation("IMPORT", "system", f"books imported from {path}: {added} added")
        return added > 0, summary

    def import_users(self, path):
        """Import users from JSON or CSV. Passwords in the file are plain text and are hashed."""
        records = self._read_records(path)
        if records is None:
            return False, "Could not read the file. Check the path and format (JSON or CSV)."
        added, failures = 0, []
        for index, record in enumerate(records, start=1):
            student_id = _pick(record, "student_id", "StudentId", "studentId", "id")
            ok, message = user_service.register_user(
                student_id,
                _pick(record, "name", "Name"),
                _pick(record, "password", "Password"),
                _pick(record, "tel", "Tel", "contact") or None,
            )
            if ok:
                added += 1
                if _pick(record, "is_admin", "IsAdmin", "isAdmin") in ("1", "True", "true"):
                    user_service.set_user_role(student_id, True)
            else:
                failures.append(f"row {index}: {message}")
        summary = f"Imported {added} of {len(records)} users."
        if failures:
            summary += " Failed rows: " + "; ".join(failures[:10])
        log_operation("IMPORT", "system", f"users imported from {path}: {added} added")
        return added > 0, summary


data_io_service = DataIOService()
