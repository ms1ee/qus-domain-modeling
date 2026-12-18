"""Data import/export in JSON and CSV formats."""
import csv
import json
import os
import re
from datetime import datetime

from config.settings import FILE_PATHS
from services.auth_service import auth_service
from services.book_service import book_service
from services.user_service import user_service
from utils.logger import log_error, log_operation

BOOK_FIELD_ALIASES = {
    "book_name": ("bookname", "title", "name"),
    "book_id": ("bookid", "id", "isbn"),
    "auth": ("auth", "author"),
    "category": ("category", "class"),
    "publisher": ("publisher", "press"),
    "publish_time": ("publishtime", "publishdate", "date"),
    "num_storage": ("numstorage", "stock", "quantity", "storage"),
}

USER_FIELD_ALIASES = {
    "student_id": ("studentid", "id", "userid"),
    "name": ("name", "username"),
    "password": ("password", "pwd"),
    "tel": ("tel", "contact", "phone", "telephone"),
    "is_admin": ("isadmin", "admin", "role"),
}


def _normalise_key(key):
    return re.sub(r"[\s_\-]", "", str(key)).lower()


def _pick(record, aliases):
    for alias in aliases:
        if alias in record:
            return record[alias]
    return None


def _text(value):
    if value is None:
        return None
    text = str(value).strip()
    return text or None


def _read_records(path):
    """Read records from a JSON or CSV file. Raises OSError/ValueError on failure."""
    ext = os.path.splitext(path)[1].lower()
    with open(path, "r", encoding="utf-8-sig", newline="") as fh:
        if ext == ".json":
            data = json.load(fh)
            if isinstance(data, dict):
                container = None
                for key in ("users", "books", "records", "data", "items"):
                    if isinstance(data.get(key), list):
                        container = data[key]
                        break
                if container is None:
                    raise ValueError("JSON object does not contain a list of records.")
                data = container
            if not isinstance(data, list):
                raise ValueError("JSON must contain a list of records.")
            return [
                {_normalise_key(k): v for k, v in item.items()}
                for item in data
                if isinstance(item, dict)
            ]
        if ext == ".csv":
            reader = csv.DictReader(fh)
            records = []
            for row in reader:
                clean = {}
                for key, value in row.items():
                    if key is None:
                        continue
                    clean[_normalise_key(key)] = value.strip() if isinstance(value, str) else value
                records.append(clean)
            return records
    raise ValueError("Unsupported file format. Use a .json or .csv file.")


class DataIOService:
    def _default_path(self, name, ext):
        stamp = datetime.now().strftime("%Y%m%d_%H%M%S")
        return os.path.join(FILE_PATHS["export_dir"], f"{name}_{stamp}{ext}")

    def export_users_csv(self, path=None):
        """Export user accounts (without password hashes) as CSV. Returns the path or None."""
        target = path or self._default_path("users_export", ".csv")
        try:
            users = user_service.get_all_users()
            os.makedirs(os.path.dirname(os.path.abspath(target)), exist_ok=True)
            with open(target, "w", newline="", encoding="utf-8") as fh:
                writer = csv.writer(fh)
                writer.writerow(["StudentId", "Name", "IsAdmin", "Tel", "CreateTime", "UpdateTime"])
                for user in users:
                    writer.writerow([
                        user.student_id, user.name, user.is_admin, user.tel or "",
                        user.create_time or "", user.update_time or "",
                    ])
            log_operation("EXPORT_USERS", auth_service.actor_id(), f"file={target} count={len(users)}")
            return target
        except (OSError, csv.Error) as exc:
            log_error("export_users", str(exc))
            return None

    def export_books_json(self, path=None):
        """Export book data as JSON. Returns the path or None."""
        target = path or self._default_path("books_export", ".json")
        try:
            books = book_service.get_all_books()
            payload = [
                {
                    "BookName": b.book_name,
                    "BookId": b.book_id,
                    "Auth": b.auth,
                    "Category": b.category,
                    "Publisher": b.publisher,
                    "PublishTime": b.publish_time,
                    "NumStorage": b.num_storage,
                    "NumCanBorrow": b.num_can_borrow,
                    "NumBookinged": b.num_bookinged,
                }
                for b in books
            ]
            os.makedirs(os.path.dirname(os.path.abspath(target)), exist_ok=True)
            with open(target, "w", encoding="utf-8") as fh:
                json.dump(payload, fh, ensure_ascii=False, indent=2)
            log_operation("EXPORT_BOOKS", auth_service.actor_id(), f"file={target} count={len(payload)}")
            return target
        except (OSError, TypeError, ValueError) as exc:
            log_error("export_books", str(exc))
            return None

    def import_books(self, path):
        """Import books from JSON or CSV. Returns (bool, message)."""
        try:
            records = _read_records(path)
        except FileNotFoundError:
            return False, f"File not found: {path}"
        except PermissionError:
            return False, "Permission denied while reading the file."
        except (OSError, ValueError, csv.Error) as exc:
            log_error("import_books", str(exc))
            return False, f"Cannot read the file: {exc}"
        imported, failures = 0, []
        for record in records:
            fields = {key: _pick(record, aliases) for key, aliases in BOOK_FIELD_ALIASES.items()}
            ok, msg = book_service.add_book(
                book_name=_text(fields["book_name"]),
                book_id=_text(fields["book_id"]),
                auth=_text(fields["auth"]),
                category=_text(fields["category"]),
                publisher=_text(fields["publisher"]),
                publish_time=_text(fields["publish_time"]),
                num_storage=_text(fields["num_storage"]) or "0",
            )
            if ok:
                imported += 1
            else:
                failures.append(f"{_text(fields['book_id']) or '?'}: {msg}")
        return self._summary("book", imported, failures)

    def import_users(self, path):
        """Import user accounts from JSON or CSV. Passwords in the file are plain text and get hashed."""
        try:
            records = _read_records(path)
        except FileNotFoundError:
            return False, f"File not found: {path}"
        except PermissionError:
            return False, "Permission denied while reading the file."
        except (OSError, ValueError, csv.Error) as exc:
            log_error("import_users", str(exc))
            return False, f"Cannot read the file: {exc}"
        imported, failures = 0, []
        for record in records:
            fields = {key: _pick(record, aliases) for key, aliases in USER_FIELD_ALIASES.items()}
            admin_flag = str(fields["is_admin"]).strip().lower() in ("1", "true", "yes", "y", "admin")
            ok, msg = user_service.create_user(
                _text(fields["student_id"]),
                _text(fields["name"]),
                str(fields["password"]) if fields["password"] is not None else "",
                _text(fields["tel"]),
                is_admin=1 if admin_flag else 0,
            )
            if ok:
                imported += 1
            else:
                failures.append(f"{_text(fields['student_id']) or '?'}: {msg}")
        return self._summary("user", imported, failures)

    @staticmethod
    def _summary(kind, imported, failures):
        message = f"Import finished: {imported} {kind}(s) imported, {len(failures)} skipped."
        if failures:
            shown = "; ".join(failures[:5])
            message += f" Details: {shown}"
            if len(failures) > 5:
                message += f" (and {len(failures) - 5} more)"
        log_operation("IMPORT", auth_service.actor_id(), f"kind={kind} ok={imported} skipped={len(failures)}")
        return True, message


data_io_service = DataIOService()
