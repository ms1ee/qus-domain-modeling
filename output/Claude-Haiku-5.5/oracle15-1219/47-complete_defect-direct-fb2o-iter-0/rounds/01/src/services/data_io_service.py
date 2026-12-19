"""Import and export of user and book data in JSON and CSV formats."""
import csv
import datetime
import json
import os

from config.settings import FILE_PATHS
from services.book_service import book_service
from services.common import current_operator
from services.user_service import user_service
from utils.logger import log_error, log_operation

USER_FIELDS = ["StudentId", "Name", "IsAdmin", "tel", "CreateTime"]
BOOK_FIELDS = ["BookName", "BookId", "Auth", "Category", "Publisher", "PublishTime",
               "NumStorage", "NumCanBorrow", "NumBookinged"]

BOOK_KEYS = {
    "book_name": ["BookName", "book_name", "title", "Title"],
    "book_id": ["BookId", "book_id", "isbn", "ISBN", "id"],
    "auth": ["Auth", "auth", "author", "Author"],
    "category": ["Category", "category"],
    "publisher": ["Publisher", "publisher"],
    "publish_time": ["PublishTime", "publish_time", "publication_time"],
    "stock": ["NumStorage", "num_storage", "stock", "Stock"],
}

USER_KEYS = {
    "student_id": ["StudentId", "student_id", "id"],
    "name": ["Name", "name"],
    "password": ["Password", "password"],
    "tel": ["tel", "Tel", "contact", "Contact"],
    "is_admin": ["IsAdmin", "is_admin", "admin"],
}


def _pick(record, keys):
    for key in keys:
        if key in record and record[key] is not None:
            text = str(record[key]).strip()
            if text != "":
                return text
    return None


def _file_error(exc):
    if isinstance(exc, FileNotFoundError):
        return "File not found."
    if isinstance(exc, PermissionError):
        return "Permission denied while accessing the file."
    return "File operation failed. See the system log for details."


class DataIOService:
    def _export_path(self, prefix, ext, path):
        if path:
            return path
        stamp = datetime.datetime.now().strftime("%Y%m%d_%H%M%S")
        return os.path.join(FILE_PATHS["export_dir"], f"{prefix}_{stamp}.{ext}")

    def _write(self, path, writer):
        try:
            os.makedirs(os.path.dirname(os.path.abspath(path)), exist_ok=True)
            with open(path, "w", encoding="utf-8", newline="") as handle:
                writer(handle)
            log_operation("EXPORT", current_operator(), path)
            return path
        except OSError as exc:
            log_error("EXPORT", str(exc))
            print(_file_error(exc))
            return None

    def export_users_csv(self, path=None):
        """Export user data (password hashes are excluded). Returns the file path or None."""
        users = user_service.get_all_users()

        def writer(handle):
            csv_writer = csv.DictWriter(handle, fieldnames=USER_FIELDS)
            csv_writer.writeheader()
            for user in users:
                csv_writer.writerow({
                    "StudentId": user.student_id,
                    "Name": user.name,
                    "IsAdmin": user.is_admin,
                    "tel": user.tel or "",
                    "CreateTime": user.create_time or "",
                })

        return self._write(self._export_path("users", "csv", path), writer)

    def export_books_json(self, path=None):
        books = [b.to_dict() for b in book_service.get_all_books()]

        def writer(handle):
            json.dump(books, handle, ensure_ascii=False, indent=2)

        return self._write(self._export_path("books", "json", path), writer)

    def export_books_csv(self, path=None):
        books = [b.to_dict() for b in book_service.get_all_books()]

        def writer(handle):
            csv_writer = csv.DictWriter(handle, fieldnames=BOOK_FIELDS)
            csv_writer.writeheader()
            for book in books:
                csv_writer.writerow({key: ("" if book[key] is None else book[key]) for key in BOOK_FIELDS})

        return self._write(self._export_path("books", "csv", path), writer)

    def _read_records(self, path):
        """Read JSON or CSV records. Returns (list_or_None, message)."""
        ext = os.path.splitext(path)[1].lower()
        try:
            if ext == ".json":
                with open(path, "r", encoding="utf-8") as handle:
                    data = json.load(handle)
                if isinstance(data, dict):
                    for key in ("users", "books", "records", "data"):
                        if isinstance(data.get(key), list):
                            data = data[key]
                            break
                if not isinstance(data, list):
                    return None, "JSON file must contain a list of records."
                return [item for item in data if isinstance(item, dict)], ""
            if ext == ".csv":
                with open(path, "r", encoding="utf-8-sig", newline="") as handle:
                    return [dict(row) for row in csv.DictReader(handle)], ""
            return None, "Unsupported file format. Use .json or .csv."
        except json.JSONDecodeError:
            return None, "Invalid JSON file."
        except UnicodeDecodeError:
            return None, "File encoding must be UTF-8."
        except csv.Error:
            return None, "Invalid CSV file."
        except (OSError, ValueError) as exc:
            if isinstance(exc, OSError):
                log_error("IMPORT", str(exc))
                return None, _file_error(exc)
            return None, "Invalid data file."

    def import_books(self, path):
        records, message = self._read_records(path)
        if records is None:
            return False, message
        imported, errors = 0, []
        for index, rec in enumerate(records, start=1):
            stock_text = _pick(rec, BOOK_KEYS["stock"]) or "0"
            try:
                int(stock_text)
            except ValueError:
                errors.append(f"Record {index}: stock is not a number")
                continue
            ok, msg = book_service.add_book(
                _pick(rec, BOOK_KEYS["book_name"]) or "",
                _pick(rec, BOOK_KEYS["book_id"]) or "",
                _pick(rec, BOOK_KEYS["auth"]) or "",
                _pick(rec, BOOK_KEYS["category"]),
                _pick(rec, BOOK_KEYS["publisher"]),
                _pick(rec, BOOK_KEYS["publish_time"]),
                stock_text,
            )
            if ok:
                imported += 1
            else:
                errors.append(f"Record {index}: {msg}")
        summary = f"Imported {imported} of {len(records)} book record(s)."
        if errors:
            summary += " Skipped: " + "; ".join(errors[:5]) + (" ..." if len(errors) > 5 else "")
        log_operation("IMPORT_BOOKS", current_operator(), summary)
        return imported > 0, summary

    def import_users(self, path):
        records, message = self._read_records(path)
        if records is None:
            return False, message
        imported, errors = 0, []
        for index, rec in enumerate(records, start=1):
            flag = (_pick(rec, USER_KEYS["is_admin"]) or "0").lower()
            ok, msg = user_service.create_user_by_admin(
                _pick(rec, USER_KEYS["student_id"]) or "",
                _pick(rec, USER_KEYS["name"]) or "",
                _pick(rec, USER_KEYS["password"]) or "",
                _pick(rec, USER_KEYS["tel"]),
                flag in ("1", "true", "yes", "y", "admin"),
            )
            if ok:
                imported += 1
            else:
                errors.append(f"Record {index}: {msg}")
        summary = f"Imported {imported} of {len(records)} user record(s)."
        if errors:
            summary += " Skipped: " + "; ".join(errors[:5]) + (" ..." if len(errors) > 5 else "")
        log_operation("IMPORT_USERS", current_operator(), summary)
        return imported > 0, summary


data_io_service = DataIOService()
