"""Import and export of user and book data in JSON and CSV formats."""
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

_MD5_RE = re.compile(r"[0-9a-fA-F]{32}")

_BOOK_ALIASES = {
    "book_name": ("bookname", "title", "name"),
    "book_id": ("bookid", "id", "isbn"),
    "auth": ("auth", "author"),
    "category": ("category", "type"),
    "publisher": ("publisher", "press"),
    "publish_time": ("publishtime", "publishdate", "publicationtime", "pubdate", "date"),
    "num_storage": ("numstorage", "stock", "storage", "quantity", "copies"),
}

_USER_ALIASES = {
    "student_id": ("studentid", "id", "account", "username"),
    "name": ("name", "fullname"),
    "password": ("password", "pwd", "passwd"),
    "tel": ("tel", "contact", "phone", "email"),
    "is_admin": ("isadmin", "admin", "role"),
}


def _normalise_key(key):
    return re.sub(r"[\s_\-]", "", str(key)).lower()


def _pick(row, aliases):
    for alias in aliases:
        value = row.get(alias)
        if value is not None and str(value).strip() != "":
            return str(value).strip()
    return ""


def _summary(label, added, failures):
    lines = [f"{label} finished: {added} record(s) imported, {len(failures)} failed."]
    for failure in failures[:5]:
        lines.append(f"  - {failure}")
    if len(failures) > 5:
        lines.append(f"  ... and {len(failures) - 5} more error(s).")
    return "\n".join(lines)


class DataIOService:
    """Bulk import/export. Imports reuse the same validation as the interactive functions."""

    @staticmethod
    def _default_path(prefix, extension):
        stamp = datetime.now().strftime("%Y%m%d_%H%M%S")
        return os.path.join(FILE_PATHS["export_dir"], f"{prefix}_{stamp}.{extension}")

    @staticmethod
    def _load_records(path):
        """Read a JSON or CSV file. Returns (records, error_message); records is None on failure."""
        if not path or not os.path.isfile(path):
            return None, f"File not found: {path}"
        extension = os.path.splitext(path)[1].lower()
        try:
            if extension == ".json":
                with open(path, "r", encoding="utf-8-sig") as handle:
                    data = json.load(handle)
                if isinstance(data, dict):
                    for key in ("books", "users", "records", "data"):
                        if isinstance(data.get(key), list):
                            data = data[key]
                            break
                if not isinstance(data, list):
                    return None, "The JSON file must contain a list of records."
                raw_rows = data
            elif extension == ".csv":
                with open(path, "r", newline="", encoding="utf-8-sig") as handle:
                    raw_rows = list(csv.DictReader(handle))
            else:
                return None, "Unsupported file type. Use a .json or .csv file."
        except PermissionError as exc:
            log_error("import", f"permission denied: {exc}")
            return None, "Permission denied while reading the file."
        except json.JSONDecodeError as exc:
            return None, f"Invalid JSON format (line {exc.lineno})."
        except csv.Error as exc:
            return None, f"Invalid CSV format: {exc}"
        except (UnicodeDecodeError, OSError) as exc:
            log_error("import", str(exc))
            return None, f"Cannot read the file: {exc}"
        records = []
        for raw in raw_rows:
            if isinstance(raw, dict):
                records.append({_normalise_key(key): value for key, value in raw.items() if key is not None})
        return records, ""

    def import_books(self, path):
        records, error = self._load_records(path)
        if records is None:
            return False, error
        added, failures = 0, []
        for index, row in enumerate(records, start=1):
            values = {field: _pick(row, aliases) for field, aliases in _BOOK_ALIASES.items()}
            stock_text = values["num_storage"] or "0"
            stock = int(stock_text) if stock_text.isdigit() else -1
            ok, message = book_service.add_book(values["book_name"], values["book_id"], values["auth"],
                                                values["category"] or None, values["publisher"] or None,
                                                values["publish_time"] or None, stock)
            if ok:
                added += 1
            else:
                failures.append(f"record {index}: {message}")
        log_operation("import_books", auth_service.operator_id(),
                      f"{path}: added {added}, failed {len(failures)}")
        return True, _summary("Book import", added, failures)

    def import_users(self, path):
        records, error = self._load_records(path)
        if records is None:
            return False, error
        added, failures = 0, []
        for index, row in enumerate(records, start=1):
            values = {field: _pick(row, aliases) for field, aliases in _USER_ALIASES.items()}
            password = values["password"]
            if not password:
                failures.append(f"record {index}: password is missing")
                continue
            is_admin = values["is_admin"].lower() in ("1", "y", "yes", "true", "admin")
            ok, message = user_service.add_user(values["student_id"], values["name"], password,
                                                values["tel"] or None, is_admin,
                                                password_is_hash=bool(_MD5_RE.fullmatch(password)),
                                                operator=auth_service.operator_id())
            if ok:
                added += 1
            else:
                failures.append(f"record {index}: {message}")
        log_operation("import_users", auth_service.operator_id(),
                      f"{path}: added {added}, failed {len(failures)}")
        return True, _summary("User import", added, failures)

    def export_users_csv(self, path=None):
        """Export user accounts (without password hashes) to CSV. Returns the file path or None."""
        target = path or self._default_path("users", "csv")
        try:
            users = user_service.get_all_users()
            os.makedirs(os.path.dirname(os.path.abspath(target)), exist_ok=True)
            with open(target, "w", newline="", encoding="utf-8") as handle:
                writer = csv.DictWriter(handle, fieldnames=["StudentId", "Name", "IsAdmin", "tel", "CreateTime"],
                                        extrasaction="ignore")
                writer.writeheader()
                for user in users:
                    writer.writerow(user)
        except OSError as exc:
            log_error("export_users_csv", str(exc))
            return None
        log_operation("export", auth_service.operator_id(), f"users exported to {target}")
        return target

    def export_books_json(self, path=None):
        """Export all book records to JSON. Returns the file path or None."""
        target = path or self._default_path("books", "json")
        records = [
            {
                "BookName": book["BookName"], "BookId": book["BookId"], "Auth": book["Auth"],
                "Category": book["Category"], "Publisher": book["Publisher"],
                "PublishTime": book["PublishTime"], "NumStorage": book["NumStorage"],
                "NumCanBorrow": book["NumCanBorrow"], "NumBookinged": book["NumBookinged"],
            }
            for book in book_service.get_all_books()
        ]
        try:
            os.makedirs(os.path.dirname(os.path.abspath(target)), exist_ok=True)
            with open(target, "w", encoding="utf-8") as handle:
                json.dump(records, handle, ensure_ascii=False, indent=2)
        except OSError as exc:
            log_error("export_books_json", str(exc))
            return None
        log_operation("export", auth_service.operator_id(), f"books exported to {target}")
        return target


data_io_service = DataIOService()
