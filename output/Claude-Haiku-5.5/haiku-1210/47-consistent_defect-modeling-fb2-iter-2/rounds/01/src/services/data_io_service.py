"""Batch import and export of users and books (JSON and CSV)."""
import csv
import datetime as dt
import json
import os
import re

from config.settings import FILE_PATHS
from services.book_service import book_service
from services.common import current_actor_id
from services.user_service import user_service
from utils.database import DatabaseError, db_manager
from utils.logger import log_error, log_operation

USER_EXPORT_SQL = "SELECT StudentId, Name, IsAdmin, tel, CreateTime, UpdateTime FROM user ORDER BY StudentId"
USER_EXPORT_FIELDS = ["StudentId", "Name", "IsAdmin", "tel", "CreateTime", "UpdateTime"]
BOOK_EXPORT_SQL = "SELECT * FROM book ORDER BY BookId"
BOOK_EXPORT_FIELDS = [
    "BookName", "BookId", "Auth", "Category", "Publisher", "PublishTime",
    "NumStorage", "NumCanBorrow", "NumBookinged", "CreateTime", "UpdateTime",
]


def _normalize(record):
    """Lower-case keys with underscores removed so 'Student_ID' matches 'studentId'."""
    result = {}
    for key, value in record.items():
        norm_key = re.sub(r"[^a-z0-9]", "", str(key).lower())
        result[norm_key] = "" if value is None else str(value).strip()
    return result


def _get(norm, *keys):
    for key in keys:
        if norm.get(key):
            return norm[key]
    return ""


class DataIOService:
    """Exports data to JSON/CSV and imports records through the regular services."""

    def _default_path(self, kind, extension):
        export_dir = FILE_PATHS["export_dir"]
        os.makedirs(export_dir, exist_ok=True)
        stamp = dt.datetime.now().strftime("%Y%m%d_%H%M%S")
        return os.path.join(export_dir, f"{kind}_{stamp}.{extension}")

    def _export(self, kind, fmt, sql, fields, path):
        try:
            rows = db_manager.execute_query(sql)
            target = path or self._default_path(kind, fmt)
            directory = os.path.dirname(os.path.abspath(target))
            os.makedirs(directory, exist_ok=True)
            if fmt == "csv":
                with open(target, "w", newline="", encoding="utf-8-sig") as handle:
                    writer = csv.DictWriter(handle, fieldnames=fields, extrasaction="ignore")
                    writer.writeheader()
                    writer.writerows(rows)
            else:
                payload = [{field: row.get(field) for field in fields} for row in rows]
                with open(target, "w", encoding="utf-8") as handle:
                    json.dump(payload, handle, ensure_ascii=False, indent=2, default=str)
        except DatabaseError as exc:
            log_error("export", str(exc))
            return None
        except (OSError, TypeError, ValueError) as exc:
            log_error("export", str(exc))
            return None
        log_operation("export_data", current_actor_id(), f"kind={kind} format={fmt} records={len(rows)}")
        return target

    def export_users_csv(self, path=None):
        return self._export("users", "csv", USER_EXPORT_SQL, USER_EXPORT_FIELDS, path)

    def export_users_json(self, path=None):
        return self._export("users", "json", USER_EXPORT_SQL, USER_EXPORT_FIELDS, path)

    def export_books_json(self, path=None):
        return self._export("books", "json", BOOK_EXPORT_SQL, BOOK_EXPORT_FIELDS, path)

    def export_books_csv(self, path=None):
        return self._export("books", "csv", BOOK_EXPORT_SQL, BOOK_EXPORT_FIELDS, path)

    def _load_records(self, path, collection_key):
        extension = os.path.splitext(path)[1].lower()
        if extension == ".json":
            with open(path, "r", encoding="utf-8-sig") as handle:
                data = json.load(handle)
            if isinstance(data, dict):
                data = data.get(collection_key, [])
            if not isinstance(data, list):
                raise ValueError("JSON file must contain a list of records.")
            for item in data:
                if not isinstance(item, dict):
                    raise ValueError("Each JSON record must be an object.")
            return data
        if extension == ".csv":
            with open(path, "r", newline="", encoding="utf-8-sig") as handle:
                return list(csv.DictReader(handle))
        raise ValueError("Unsupported file type. Use a .json or .csv file.")

    @staticmethod
    def _summary(kind, imported, errors):
        text = f"Imported {imported} {kind} record(s); {len(errors)} failed."
        if errors:
            text += "\n  " + "\n  ".join(errors[:5])
            if len(errors) > 5:
                text += f"\n  ... and {len(errors) - 5} more."
        return text

    def import_users(self, path):
        """Import users from a JSON or CSV file. Returns (bool, message)."""
        try:
            records = self._load_records(path, "users")
        except FileNotFoundError:
            return False, "File not found. Check the path and try again."
        except PermissionError:
            return False, "Permission denied while reading the file."
        except json.JSONDecodeError:
            return False, "The JSON file is malformed."
        except (ValueError, UnicodeDecodeError, csv.Error) as exc:
            return False, f"Invalid file: {exc}"
        except OSError:
            return False, "The file could not be read."
        imported, errors = 0, []
        for index, record in enumerate(records, start=1):
            norm = _normalize(record)
            is_admin = _get(norm, "isadmin").lower() in ("1", "true", "yes", "y")
            ok, message = user_service.add_user(
                _get(norm, "studentid"),
                _get(norm, "name"),
                _get(norm, "password"),
                _get(norm, "tel") or None,
                1 if is_admin else 0,
            )
            if ok:
                imported += 1
            else:
                errors.append(f"record {index}: {message}")
        return True, self._summary("user", imported, errors)

    def import_books(self, path):
        """Import books from a JSON or CSV file. Returns (bool, message)."""
        try:
            records = self._load_records(path, "books")
        except FileNotFoundError:
            return False, "File not found. Check the path and try again."
        except PermissionError:
            return False, "Permission denied while reading the file."
        except json.JSONDecodeError:
            return False, "The JSON file is malformed."
        except (ValueError, UnicodeDecodeError, csv.Error) as exc:
            return False, f"Invalid file: {exc}"
        except OSError:
            return False, "The file could not be read."
        imported, errors = 0, []
        for index, record in enumerate(records, start=1):
            norm = _normalize(record)
            ok, message = book_service.add_book(
                _get(norm, "bookname", "title"),
                _get(norm, "bookid"),
                _get(norm, "auth", "author"),
                _get(norm, "category") or None,
                _get(norm, "publisher") or None,
                _get(norm, "publishtime") or None,
                _get(norm, "numstorage", "stock") or "0",
            )
            if ok:
                imported += 1
            else:
                errors.append(f"record {index}: {message}")
        return True, self._summary("book", imported, errors)


data_io_service = DataIOService()
