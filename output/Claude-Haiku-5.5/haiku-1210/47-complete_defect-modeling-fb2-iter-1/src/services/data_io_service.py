"""Import and export of user and book data in JSON and CSV formats."""
import csv
import json
import os

from services.auth_service import auth_service
from services.book_service import book_service
from services.user_service import user_service
from utils.database import DatabaseError
from utils.logger import log_error, log_operation

USER_EXPORT_FIELDS = ["StudentId", "Name", "IsAdmin", "tel", "CreateTime", "UpdateTime"]


def _ensure_parent(path):
    os.makedirs(os.path.dirname(os.path.abspath(path)), exist_ok=True)


def _lookup(record, *names):
    """Case-insensitive field lookup; returns a stripped string ('' when absent)."""
    lowered = {str(key).strip().lower(): value for key, value in record.items() if key is not None}
    for name in names:
        value = lowered.get(name.lower())
        if value is not None:
            return str(value).strip()
    return ""


class DataIOService:
    def export_users_csv(self, path):
        """Export users (without password hashes) as CSV. Returns bool."""
        try:
            users = user_service.get_all_users()
            _ensure_parent(path)
            with open(path, "w", newline="", encoding="utf-8") as handle:
                writer = csv.DictWriter(handle, fieldnames=USER_EXPORT_FIELDS)
                writer.writeheader()
                for user in users:
                    writer.writerow({
                        "StudentId": user.student_id,
                        "Name": user.name,
                        "IsAdmin": int(user.is_admin),
                        "tel": user.tel or "",
                        "CreateTime": user.create_time or "",
                        "UpdateTime": user.update_time or "",
                    })
        except (OSError, DatabaseError) as exc:
            log_error("EXPORT_USERS", str(exc))
            return False
        log_operation("EXPORT_USERS", auth_service.operator_id(), f"path={path}")
        return True

    def export_books_json(self, path):
        """Export all books as a JSON list. Returns bool."""
        try:
            records = [
                {
                    "book_name": book.book_name,
                    "book_id": book.book_id,
                    "auth": book.author,
                    "category": book.category,
                    "publisher": book.publisher,
                    "publish_time": book.publish_time,
                    "num_storage": book.num_storage,
                    "num_can_borrow": book.num_can_borrow,
                    "num_booked": book.num_booked,
                }
                for book in book_service.get_all_books()
            ]
            _ensure_parent(path)
            with open(path, "w", encoding="utf-8") as handle:
                json.dump(records, handle, ensure_ascii=False, indent=2)
        except (OSError, TypeError, ValueError) as exc:
            log_error("EXPORT_BOOKS", str(exc))
            return False
        log_operation("EXPORT_BOOKS", auth_service.operator_id(), f"path={path}")
        return True

    def _load_records(self, path):
        """Return (records, error_message). Supports .json and .csv files."""
        lower = str(path).lower()
        try:
            if lower.endswith(".json"):
                with open(path, "r", encoding="utf-8") as handle:
                    data = json.load(handle)
                if isinstance(data, dict):
                    for key in ("books", "users", "records", "data"):
                        if isinstance(data.get(key), list):
                            data = data[key]
                            break
                    else:
                        return None, "JSON must contain a list of records."
                if not isinstance(data, list):
                    return None, "JSON must contain a list of records."
                return [item for item in data if isinstance(item, dict)], None
            if lower.endswith(".csv"):
                with open(path, "r", newline="", encoding="utf-8-sig") as handle:
                    return list(csv.DictReader(handle)), None
            return None, "Unsupported file type. Use a .json or .csv file."
        except FileNotFoundError:
            return None, f"File not found: {path}"
        except PermissionError:
            return None, f"Permission denied when reading: {path}"
        except json.JSONDecodeError as exc:
            return None, f"Invalid JSON file: {exc}"
        except (OSError, UnicodeDecodeError, csv.Error) as exc:
            log_error("IMPORT_READ", str(exc))
            return None, f"Could not read the file: {exc}"

    def import_books(self, path):
        records, error = self._load_records(path)
        if error:
            return False, error
        imported = skipped = 0
        for record in records:
            stock_text = _lookup(record, "num_storage", "NumStorage", "stock") or "0"
            try:
                stock = int(stock_text)
            except ValueError:
                skipped += 1
                continue
            ok, _ = book_service.add_book(
                _lookup(record, "book_name", "BookName", "title"),
                _lookup(record, "book_id", "BookId", "isbn"),
                _lookup(record, "auth", "Auth", "author"),
                _lookup(record, "category", "Category") or None,
                _lookup(record, "publisher", "Publisher") or None,
                _lookup(record, "publish_time", "PublishTime") or None,
                stock,
            )
            if ok:
                imported += 1
            else:
                skipped += 1
        log_operation("IMPORT_BOOKS", auth_service.operator_id(), f"path={path} imported={imported}")
        return True, f"Import finished: {imported} book(s) imported, {skipped} skipped (duplicate or invalid rows)."

    def import_users(self, path):
        records, error = self._load_records(path)
        if error:
            return False, error
        imported = skipped = 0
        for record in records:
            admin_flag = _lookup(record, "is_admin", "IsAdmin").lower() in ("1", "true", "yes", "y")
            ok, _ = user_service.register_user(
                _lookup(record, "student_id", "StudentId"),
                _lookup(record, "name", "Name"),
                _lookup(record, "password", "Password"),
                _lookup(record, "tel", "contact") or None,
            )
            if ok:
                imported += 1
                if admin_flag:
                    user_service.set_admin_role(_lookup(record, "student_id", "StudentId"), True)
            else:
                skipped += 1
        log_operation("IMPORT_USERS", auth_service.operator_id(), f"path={path} imported={imported}")
        return True, (
            f"Import finished: {imported} user(s) imported, {skipped} skipped "
            "(duplicate, invalid, or missing password rows)."
        )


data_io_service = DataIOService()
