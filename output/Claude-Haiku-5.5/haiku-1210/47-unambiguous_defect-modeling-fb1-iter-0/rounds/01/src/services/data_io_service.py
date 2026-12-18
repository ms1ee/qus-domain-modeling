"""Batch import and export of user and book data (JSON and CSV)."""
import csv
import json
import os
from datetime import datetime

from config.settings import FILE_PATHS
from services.auth_service import auth_service
from services.book_service import book_service
from services.user_service import user_service
from utils.database import DatabaseError, db_manager
from utils.logger import log_error, log_operation

BOOK_FIELDS = ["BookName", "BookId", "Auth", "Category", "Publisher", "PublishTime", "NumStorage"]
USER_FIELDS = ["StudentId", "Name", "tel", "IsAdmin"]
BOOK_EXPORT_SQL = ("SELECT BookName, BookId, Auth, Category, Publisher, PublishTime, NumStorage "
                   "FROM book ORDER BY BookId")
USER_EXPORT_SQL = "SELECT StudentId, Name, tel, IsAdmin FROM user ORDER BY StudentId"

_BOOK_ALIASES = {
    "bookname": "BookName", "title": "BookName", "bookid": "BookId", "id": "BookId",
    "auth": "Auth", "author": "Auth", "category": "Category", "publisher": "Publisher",
    "publishtime": "PublishTime", "publishdate": "PublishTime", "numstorage": "NumStorage",
    "stock": "NumStorage", "quantity": "NumStorage",
}
_USER_ALIASES = {
    "studentid": "StudentId", "id": "StudentId", "name": "Name", "password": "Password",
    "tel": "tel", "contact": "tel", "isadmin": "IsAdmin", "admin": "IsAdmin",
}


def _actor():
    user = auth_service.current_user
    return user.student_id if user else "system"


def _normalize(record, aliases):
    result = {}
    for key, value in record.items():
        if key is None:
            continue
        canonical = aliases.get(str(key).strip().lower().replace("_", "").replace(" ", ""))
        if canonical and canonical not in result:
            result[canonical] = value
    return result


def _read_records(path, aliases):
    """Read records from a JSON or CSV file. Raises OSError or ValueError on failure."""
    extension = os.path.splitext(path)[1].lower()
    if extension == ".json":
        with open(path, "r", encoding="utf-8") as handle:
            data = json.load(handle)
        if isinstance(data, dict):
            found = None
            for key in ("books", "users", "records", "data"):
                if isinstance(data.get(key), list):
                    found = data[key]
                    break
            if found is None:
                raise ValueError("JSON object must contain a list of records.")
            data = found
        if not isinstance(data, list):
            raise ValueError("JSON content must be a list of records.")
        records = [item for item in data if isinstance(item, dict)]
    elif extension == ".csv":
        with open(path, "r", encoding="utf-8-sig", newline="") as handle:
            records = list(csv.DictReader(handle))
    else:
        raise ValueError("Unsupported file type. Use a .json or .csv file.")
    return [_normalize(record, aliases) for record in records]


def _truthy(value):
    if isinstance(value, bool):
        return value
    if isinstance(value, (int, float)):
        return value == 1
    return str(value or "").strip().lower() in ("1", "true", "yes", "y")


class DataIOService:
    # ----- export ------------------------------------------------------------
    def _export(self, rows, fields, name, fmt):
        if fmt not in ("json", "csv"):
            return None
        try:
            os.makedirs(FILE_PATHS["export_dir"], exist_ok=True)
            stamp = datetime.now().strftime("%Y%m%d_%H%M%S")
            path = os.path.join(FILE_PATHS["export_dir"], f"{name}_{stamp}.{fmt}")
            if fmt == "json":
                with open(path, "w", encoding="utf-8") as handle:
                    json.dump(rows, handle, ensure_ascii=False, indent=2, default=str)
            else:
                with open(path, "w", encoding="utf-8", newline="") as handle:
                    writer = csv.DictWriter(handle, fieldnames=fields)
                    writer.writeheader()
                    for row in rows:
                        writer.writerow({key: row.get(key) for key in fields})
            log_operation("export", _actor(), f"{name} as {fmt} -> {path}")
            return path
        except (OSError, DatabaseError) as exc:
            log_error("export", f"{name}: {exc}")
            return None

    def export_users(self, fmt="csv"):
        """Export user data (password hashes are never exported). Returns the file path or None."""
        try:
            rows = db_manager.execute_query(USER_EXPORT_SQL)
        except DatabaseError as exc:
            log_error("export_users", str(exc))
            return None
        return self._export(rows, USER_FIELDS, "users", fmt)

    def export_books(self, fmt="json"):
        """Export book data. Returns the file path or None."""
        try:
            rows = db_manager.execute_query(BOOK_EXPORT_SQL)
        except DatabaseError as exc:
            log_error("export_books", str(exc))
            return None
        return self._export(rows, BOOK_FIELDS, "books", fmt)

    # ----- import ------------------------------------------------------------
    @staticmethod
    def _file_error(exc, path):
        if isinstance(exc, FileNotFoundError):
            return f"File not found: {path}"
        if isinstance(exc, PermissionError):
            return "Permission denied when reading the file."
        return f"Could not read the file: {exc}"

    def import_books(self, path):
        """Import books from JSON or CSV, skipping invalid or duplicate IDs. Returns (success, message)."""
        try:
            records = _read_records(path, _BOOK_ALIASES)
        except (OSError, ValueError) as exc:
            log_error("import_books", str(exc))
            return False, self._file_error(exc, path)
        imported, failed = 0, []
        for index, record in enumerate(records, start=1):
            ok, message = book_service.add_book(
                record.get("BookName"), record.get("BookId"), record.get("Auth"),
                record.get("Category"), record.get("Publisher"),
                record.get("PublishTime") or None, record.get("NumStorage") or 0)
            if ok:
                imported += 1
            else:
                failed.append(f"record {index}: {message}")
        log_operation("import_books", _actor(), f"path={path} imported={imported} skipped={len(failed)}")
        summary = f"Imported {imported} book(s); {len(failed)} record(s) skipped."
        if failed:
            summary += "\n  " + "\n  ".join(failed[:5])
            if len(failed) > 5:
                summary += f"\n  ... and {len(failed) - 5} more."
        return True, summary

    def import_users(self, path):
        """Import users from JSON or CSV. Passwords are hashed on import. Returns (success, message)."""
        try:
            records = _read_records(path, _USER_ALIASES)
        except (OSError, ValueError) as exc:
            log_error("import_users", str(exc))
            return False, self._file_error(exc, path)
        imported, failed = 0, []
        for index, record in enumerate(records, start=1):
            password = record.get("Password")
            if password is None or str(password) == "":
                failed.append(f"record {index}: password is missing")
                continue
            ok, message = user_service.register_user(
                record.get("StudentId"), record.get("Name"), str(password), record.get("tel") or None)
            if ok:
                imported += 1
                if _truthy(record.get("IsAdmin")):
                    user_service.set_user_role(str(record.get("StudentId")).strip(), True)
            else:
                failed.append(f"record {index}: {message}")
        log_operation("import_users", _actor(), f"path={path} imported={imported} skipped={len(failed)}")
        summary = f"Imported {imported} user(s); {len(failed)} record(s) skipped."
        if failed:
            summary += "\n  " + "\n  ".join(failed[:5])
            if len(failed) > 5:
                summary += f"\n  ... and {len(failed) - 5} more."
        return True, summary


data_io_service = DataIOService()
