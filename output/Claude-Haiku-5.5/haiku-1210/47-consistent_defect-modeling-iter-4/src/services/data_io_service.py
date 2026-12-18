"""Import and export of user and book data in JSON and CSV formats."""
import csv
import json
import os
import re

from services.auth_service import current_operator
from services.book_service import book_service
from services.user_service import user_service
from utils.logger import log_error, log_operation

USER_EXPORT_FIELDS = ["StudentId", "Name", "IsAdmin", "tel", "CreateTime", "UpdateTime"]
BOOK_EXPORT_FIELDS = ["BookId", "BookName", "Auth", "Category", "Publisher", "PublishTime",
                      "NumStorage", "NumCanBorrow", "NumBookinged"]


def _normalize(row):
    """Lower-case keys without spaces/underscores, and blank out None values."""
    normalized = {}
    for key, value in row.items():
        if key is None:
            continue
        clean_key = re.sub(r"[\s_\-]", "", str(key)).lower()
        if value is None:
            clean_value = ""
        elif isinstance(value, str):
            clean_value = value.strip()
        else:
            clean_value = value
        normalized[clean_key] = clean_value
    return normalized


def _first(normalized, *keys):
    for key in keys:
        value = normalized.get(key)
        if value not in (None, ""):
            return value
    return ""


def _to_flag(value):
    return 1 if str(value).strip().lower() in ("1", "true", "yes", "y", "admin") else 0


class DataIOService:
    """Exports and imports data files. Methods return (success, message)."""

    # ----- export ------------------------------------------------------------
    def _write(self, path, fmt, rows, fields):
        fmt = (fmt or "").lower()
        if fmt not in ("csv", "json"):
            return False, "Unsupported format. Use csv or json."
        if not path:
            return False, "An output file path is required."
        try:
            directory = os.path.dirname(os.path.abspath(path))
            os.makedirs(directory, exist_ok=True)
            if fmt == "csv":
                with open(path, "w", newline="", encoding="utf-8-sig") as handle:
                    writer = csv.DictWriter(handle, fieldnames=fields, extrasaction="ignore")
                    writer.writeheader()
                    writer.writerows(rows)
            else:
                with open(path, "w", encoding="utf-8") as handle:
                    json.dump(rows, handle, ensure_ascii=False, indent=2)
        except PermissionError:
            log_error("data_export", f"permission denied: {path}")
            return False, "Permission denied: cannot write to the target file."
        except OSError as exc:
            log_error("data_export", str(exc))
            return False, "File error: unable to write the export file."
        log_operation("data_export", current_operator(), f"file={path}, records={len(rows)}")
        return True, f"Exported {len(rows)} record(s) to {path}."

    def export_users(self, path, fmt="csv"):
        """Export user data (passwords are never exported)."""
        rows = [
            {
                "StudentId": user.student_id,
                "Name": user.name,
                "IsAdmin": user.is_admin,
                "tel": user.tel or "",
                "CreateTime": user.create_time or "",
                "UpdateTime": user.update_time or "",
            }
            for user in user_service.get_all_users()
        ]
        return self._write(path, fmt, rows, USER_EXPORT_FIELDS)

    def export_books(self, path, fmt="json"):
        """Export book data."""
        rows = [book.to_dict() for book in book_service.get_all_books()]
        return self._write(path, fmt, rows, BOOK_EXPORT_FIELDS)

    # ----- import ------------------------------------------------------------
    @staticmethod
    def _read_records(path):
        """Return (records, error_message). records is None when the file cannot be read."""
        try:
            extension = os.path.splitext(path)[1].lower()
            if extension == ".json":
                with open(path, encoding="utf-8") as handle:
                    data = json.load(handle)
                if isinstance(data, dict):
                    candidates = [data.get(key) for key in ("users", "books", "records", "data")
                                  if isinstance(data.get(key), list)]
                    if not candidates:
                        return None, "JSON object must contain a 'users', 'books' or 'records' list."
                    data = candidates[0]
                if not isinstance(data, list) or not all(isinstance(item, dict) for item in data):
                    return None, "JSON must contain a list of objects."
                return data, ""
            if extension == ".csv":
                with open(path, newline="", encoding="utf-8-sig") as handle:
                    return list(csv.DictReader(handle)), ""
            return None, "Unsupported file type. Use a .json or .csv file."
        except FileNotFoundError:
            return None, "File not found."
        except PermissionError:
            return None, "Permission denied while reading the file."
        except json.JSONDecodeError:
            return None, "The JSON file is malformed."
        except UnicodeDecodeError:
            return None, "The file encoding must be UTF-8."
        except csv.Error:
            return None, "The CSV file is malformed."
        except OSError:
            return None, "Unable to read the file."

    def import_users(self, path):
        """Import users from a JSON or CSV file. Passwords in the file are hashed on import."""
        records, error = self._read_records(path)
        if records is None:
            return False, error
        created, failures = 0, []
        for index, raw in enumerate(records, 1):
            row = _normalize(raw)
            password = _first(row, "password")
            if not password:
                failures.append(f"row {index}: missing password")
                continue
            ok, message = user_service.create_user(
                str(_first(row, "studentid", "id")),
                str(_first(row, "name")),
                str(password),
                tel=str(_first(row, "tel", "contact")) or None,
                is_admin=_to_flag(_first(row, "isadmin", "admin") or 0),
            )
            if ok:
                created += 1
            else:
                failures.append(f"row {index}: {message}")
        log_operation("data_import_users", current_operator(), f"file={path}, created={created}")
        return True, self._summary("user", created, failures)

    def import_books(self, path):
        """Import books from a JSON or CSV file."""
        records, error = self._read_records(path)
        if records is None:
            return False, error
        created, failures = 0, []
        for index, raw in enumerate(records, 1):
            row = _normalize(raw)
            publish_time = _first(row, "publishtime", "publishdate")
            ok, message = book_service.add_book(
                book_name=str(_first(row, "bookname", "title")),
                book_id=str(_first(row, "bookid", "id", "isbn")),
                auth=str(_first(row, "auth", "author")),
                category=str(_first(row, "category")) or None,
                publisher=str(_first(row, "publisher")) or None,
                publish_time=str(publish_time) if publish_time else None,
                num_storage=_first(row, "numstorage", "stock", "quantity") or 0,
            )
            if ok:
                created += 1
            else:
                failures.append(f"row {index}: {message}")
        log_operation("data_import_books", current_operator(), f"file={path}, created={created}")
        return True, self._summary("book", created, failures)

    @staticmethod
    def _summary(kind, created, failures):
        text = f"Imported {created} {kind}(s); {len(failures)} record(s) skipped."
        if failures:
            text += " First problems: " + "; ".join(failures[:5])
        return text


data_io_service = DataIOService()
