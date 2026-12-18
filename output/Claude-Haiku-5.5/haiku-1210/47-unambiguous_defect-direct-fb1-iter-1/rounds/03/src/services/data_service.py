"""Import and export of users and books in JSON and CSV formats."""
import csv
import json
import os
import re

from config.settings import FILE_PATHS
from services.auth_service import auth_service
from services.book_service import book_service
from services.user_service import user_service
from utils.logger import log_error, log_operation
from utils.timeutil import file_timestamp

USER_EXPORT_COLUMNS = ["StudentId", "Name", "IsAdmin", "tel", "CreateTime", "UpdateTime"]
BOOK_EXPORT_COLUMNS = [
    "BookName", "BookId", "Auth", "Category", "Publisher", "PublishTime",
    "NumStorage", "NumCanBorrow", "NumBookinged", "CreateTime", "UpdateTime",
]
HASH_RE = re.compile(r"^[0-9a-fA-F]{32}$")
TRUE_VALUES = {"1", "true", "yes", "y", "admin", "administrator"}
FILE_ERRORS = (OSError, ValueError, csv.Error)


def _normalize(key):
    return re.sub(r"[^a-z0-9]", "", str(key).lower())


def _extract(record, *aliases):
    """Find the first non-empty value among aliases (case/underscore-insensitive keys)."""
    normalized = {}
    for key, value in record.items():
        normalized.setdefault(_normalize(key), value)
    for alias in aliases:
        value = normalized.get(alias)
        if value is None:
            continue
        text = str(value).strip()
        if text:
            return text
    return None


def _load_records(path):
    extension = os.path.splitext(path)[1].lower()
    with open(path, "r", encoding="utf-8-sig", newline="") as handle:
        if extension == ".json":
            data = json.load(handle)
            if isinstance(data, dict):
                lists = [value for value in data.values() if isinstance(value, list)]
                if not lists:
                    raise ValueError("JSON object does not contain a list of records.")
                data = lists[0]
            if not isinstance(data, list):
                raise ValueError("JSON must contain a list of records.")
            return [item for item in data if isinstance(item, dict)]
        if extension == ".csv":
            return list(csv.DictReader(handle))
    raise ValueError("Unsupported file format. Use a .json or .csv file.")


def _describe_error(exc):
    if isinstance(exc, FileNotFoundError):
        return "file not found"
    if isinstance(exc, PermissionError):
        return "permission denied"
    return str(exc)


class DataService:
    def _default_path(self, name, extension):
        os.makedirs(FILE_PATHS["export_dir"], exist_ok=True)
        return os.path.join(FILE_PATHS["export_dir"], f"{name}_{file_timestamp()}.{extension}")

    def _write_csv(self, path, columns, rows):
        with open(path, "w", encoding="utf-8", newline="") as handle:
            writer = csv.DictWriter(handle, fieldnames=columns, extrasaction="ignore")
            writer.writeheader()
            for row in rows:
                writer.writerow(row)

    def _write_json(self, path, rows):
        with open(path, "w", encoding="utf-8") as handle:
            json.dump(rows, handle, ensure_ascii=False, indent=2, default=str)

    def export_users_csv(self, path=None):
        """Export user data (without password hashes) as CSV. Returns the file path or None."""
        try:
            target = path or self._default_path("users", "csv")
            self._write_csv(target, USER_EXPORT_COLUMNS, user_service.get_all_users())
        except FILE_ERRORS as exc:
            log_error("export_users_csv", str(exc))
            print(f"Export failed: {_describe_error(exc)}.")
            return None
        log_operation("export_users", auth_service.operator_id(), f"csv -> {target}")
        return target

    def export_books_json(self, path=None):
        """Export book data as JSON. Returns the file path or None."""
        try:
            target = path or self._default_path("books", "json")
            self._write_json(target, book_service.get_all_books())
        except FILE_ERRORS as exc:
            log_error("export_books_json", str(exc))
            print(f"Export failed: {_describe_error(exc)}.")
            return None
        log_operation("export_books", auth_service.operator_id(), f"json -> {target}")
        return target

    def export_books_csv(self, path=None):
        """Export book data as CSV. Returns the file path or None."""
        try:
            target = path or self._default_path("books", "csv")
            self._write_csv(target, BOOK_EXPORT_COLUMNS, book_service.get_all_books())
        except FILE_ERRORS as exc:
            log_error("export_books_csv", str(exc))
            print(f"Export failed: {_describe_error(exc)}.")
            return None
        log_operation("export_books", auth_service.operator_id(), f"csv -> {target}")
        return target

    def import_books(self, path):
        """Import books from a JSON or CSV file. Returns (bool success, str message)."""
        try:
            records = _load_records(path)
        except FILE_ERRORS as exc:
            log_error("import_books", f"{path}: {exc}")
            return False, f"Could not read the file: {_describe_error(exc)}."
        if not records:
            return False, "No records were found in the file."

        added, failures = 0, []
        for index, record in enumerate(records, start=1):
            ok, message = book_service.add_book(
                book_name=_extract(record, "bookname", "title", "name") or "",
                book_id=_extract(record, "bookid", "id", "isbn") or "",
                auth=_extract(record, "auth", "author") or "",
                category=_extract(record, "category", "type"),
                publisher=_extract(record, "publisher", "press"),
                publish_time=_extract(record, "publishtime", "publishdate", "publicationdate"),
                num_storage=_extract(record, "numstorage", "stock", "quantity", "storage") or 0,
            )
            if ok:
                added += 1
            else:
                failures.append(f"record {index}: {message}")

        summary = f"Imported {added} book(s). Skipped {len(failures)} record(s)."
        for item in failures[:5]:
            summary += f"\n  - {item}"
        if len(failures) > 5:
            summary += f"\n  ... and {len(failures) - 5} more."
        log_operation("import_books", auth_service.operator_id(), f"file={path} added={added} skipped={len(failures)}")
        return added > 0, summary

    def import_users(self, path):
        """Import users from a JSON or CSV file. Returns (bool success, str message)."""
        try:
            records = _load_records(path)
        except FILE_ERRORS as exc:
            log_error("import_users", f"{path}: {exc}")
            return False, f"Could not read the file: {_describe_error(exc)}."
        if not records:
            return False, "No records were found in the file."

        added, failures = 0, []
        for index, record in enumerate(records, start=1):
            password = _extract(record, "password", "pwd", "passwd")
            if password is None:
                failures.append(f"record {index}: missing password")
                continue
            role = _extract(record, "isadmin", "admin", "role", "isadministrator")
            ok, message = user_service.import_user(
                student_id=_extract(record, "studentid", "id", "studentno", "account") or "",
                name=_extract(record, "name", "username", "fullname") or "",
                password=password,
                tel=_extract(record, "tel", "phone", "contact", "email"),
                is_admin=role is not None and role.lower() in TRUE_VALUES,
                password_is_hashed=bool(HASH_RE.match(password)),
            )
            if ok:
                added += 1
            else:
                failures.append(f"record {index}: {message}")

        summary = f"Imported {added} user(s). Skipped {len(failures)} record(s)."
        for item in failures[:5]:
            summary += f"\n  - {item}"
        if len(failures) > 5:
            summary += f"\n  ... and {len(failures) - 5} more."
        log_operation("import_users", auth_service.operator_id(), f"file={path} added={added} skipped={len(failures)}")
        return added > 0, summary


data_service = DataService()
