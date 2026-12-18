"""JSON/CSV import and export of user and book data."""
import csv
import json
import os
from datetime import datetime

from config.settings import FILE_PATHS
from services.auth_service import auth_service
from services.book_service import book_service
from services.user_service import user_service
from utils.database import DatabaseError, db_manager
from utils.encrypt import encryptor
from utils.logger import log_error, log_operation
from utils.validators import is_md5_hash, validator

USER_FIELDS = ["StudentId", "Name", "Password", "IsAdmin", "tel", "CreateTime"]
BOOK_FIELDS = ["BookName", "BookId", "Auth", "Category", "Publisher", "PublishTime",
               "NumStorage", "NumCanBorrow", "NumBookinged"]


def _s(value):
    return "" if value is None else str(value).strip()


def _first(record, *keys):
    for key in keys:
        if key in record and record[key] is not None and _s(record[key]) != "":
            return _s(record[key])
    return ""


def _os_error_message(exc):
    if isinstance(exc, FileNotFoundError):
        return "File or directory not found."
    if isinstance(exc, PermissionError):
        return "Permission denied when accessing the file."
    return "File operation failed. Check the file path and try again."


class DataIOService:
    """Exports to and imports from .json or .csv files."""

    @staticmethod
    def _format_of(file_path):
        extension = os.path.splitext(str(file_path or ""))[1].lower()
        if extension == ".json":
            return "json"
        if extension == ".csv":
            return "csv"
        return None

    def default_export_path(self, kind, fmt):
        stamp = datetime.now().strftime("%Y%m%d_%H%M%S")
        return os.path.join(FILE_PATHS["export_dir"], f"{kind}_{stamp}.{fmt}")

    def _write_records(self, file_path, fmt, records, fields):
        directory = os.path.dirname(os.path.abspath(file_path))
        os.makedirs(directory, exist_ok=True)
        if fmt == "json":
            with open(file_path, "w", encoding="utf-8") as handle:
                json.dump(records, handle, ensure_ascii=False, indent=2, default=str)
        else:
            with open(file_path, "w", encoding="utf-8", newline="") as handle:
                writer = csv.DictWriter(handle, fieldnames=fields)
                writer.writeheader()
                for record in records:
                    writer.writerow({key: ("" if record.get(key) is None else record.get(key))
                                     for key in fields})

    def export_users(self, file_path):
        fmt = self._format_of(file_path)
        if fmt is None:
            return False, "Unsupported file type. Use a .json or .csv file name."
        try:
            rows = db_manager.execute_query(
                "SELECT StudentId, Name, Password, IsAdmin, tel, CreateTime FROM user ORDER BY StudentId")
            self._write_records(file_path, fmt, rows, USER_FIELDS)
        except DatabaseError:
            return False, "Export failed: the database is unavailable."
        except OSError as exc:
            log_error("export_users", str(exc))
            return False, f"Export failed. {_os_error_message(exc)}"
        log_operation("export_users", auth_service.actor_id(), f"Exported {len(rows)} users to {file_path}")
        return True, (f"Exported {len(rows)} user(s) to {file_path}. Passwords are exported "
                      "as MD5 hashes.")

    def export_books(self, file_path):
        fmt = self._format_of(file_path)
        if fmt is None:
            return False, "Unsupported file type. Use a .json or .csv file name."
        try:
            rows = db_manager.execute_query(
                "SELECT BookName, BookId, Auth, Category, Publisher, PublishTime, NumStorage, "
                "NumCanBorrow, NumBookinged FROM book ORDER BY BookId")
            self._write_records(file_path, fmt, rows, BOOK_FIELDS)
        except DatabaseError:
            return False, "Export failed: the database is unavailable."
        except OSError as exc:
            log_error("export_books", str(exc))
            return False, f"Export failed. {_os_error_message(exc)}"
        log_operation("export_books", auth_service.actor_id(), f"Exported {len(rows)} books to {file_path}")
        return True, f"Exported {len(rows)} book(s) to {file_path}."

    def _read_records(self, file_path):
        """Return (list_of_dicts, None) on success or (None, error_message) on failure."""
        fmt = self._format_of(file_path)
        if fmt is None:
            return None, "Unsupported file type. Use a .json or .csv file."
        try:
            with open(file_path, "r", encoding="utf-8-sig", newline="") as handle:
                if fmt == "json":
                    data = json.load(handle)
                    if isinstance(data, dict):
                        data = next((value for value in data.values() if isinstance(value, list)), None)
                    if not isinstance(data, list):
                        return None, "JSON file must contain a list of records."
                else:
                    data = list(csv.DictReader(handle))
        except FileNotFoundError as exc:
            return None, _os_error_message(exc)
        except PermissionError as exc:
            return None, _os_error_message(exc)
        except (ValueError, csv.Error) as exc:
            log_error("import_parse", str(exc))
            return None, "The file could not be parsed. Check that it is valid JSON or CSV."
        except OSError as exc:
            log_error("import_read", str(exc))
            return None, _os_error_message(exc)
        records = []
        for item in data:
            if isinstance(item, dict):
                records.append({str(k).strip(): v for k, v in item.items() if k is not None})
        return records, None

    def import_users(self, file_path):
        records, error = self._read_records(file_path)
        if records is None:
            return False, f"Import failed. {error}"
        created = skipped = invalid = 0
        for record in records:
            sid = _first(record, "StudentId", "student_id")
            name = _first(record, "Name", "name")
            password = _first(record, "Password", "password")
            tel = _first(record, "tel", "Tel", "contact") or None
            is_admin = 1 if _first(record, "IsAdmin", "is_admin").lower() in ("1", "true", "yes") else 0
            if not validator.validate_student_id(sid)[0] or not validator.validate_name(name)[0] \
                    or not validator.validate_tel(tel or "")[0]:
                invalid += 1
                continue
            if is_md5_hash(password):
                password_hash = password
            else:
                if not validator.validate_password(password)[0]:
                    invalid += 1
                    continue
                password_hash = encryptor.md5_hash(password)
            if user_service.get_user_by_id(sid) is not None:
                skipped += 1
                continue
            ok, _message = user_service.add_user_record(sid, name, password_hash, is_admin, tel)
            if ok:
                created += 1
            else:
                invalid += 1
        log_operation("import_users", auth_service.actor_id(),
                      f"Import from {file_path}: {created} created, {skipped} skipped, {invalid} invalid")
        return True, (f"User import finished: {created} created, {skipped} skipped "
                      f"(already exist), {invalid} invalid.")

    def import_books(self, file_path):
        records, error = self._read_records(file_path)
        if records is None:
            return False, f"Import failed. {error}"
        created = skipped = invalid = 0
        for record in records:
            bid = _first(record, "BookId", "book_id")
            name = _first(record, "BookName", "title", "book_name")
            author = _first(record, "Auth", "author")
            category = _first(record, "Category", "category") or None
            publisher = _first(record, "Publisher", "publisher") or None
            publish_time = _first(record, "PublishTime", "publish_time") or None
            stock = _first(record, "NumStorage", "stock", "num_storage") or "0"
            if not bid or book_service.get_book_by_id(bid) is not None:
                skipped += 1
                continue
            ok, _message = book_service.add_book(name, bid, author, category, publisher,
                                                 publish_time, stock)
            if ok:
                created += 1
            else:
                invalid += 1
        log_operation("import_books", auth_service.actor_id(),
                      f"Import from {file_path}: {created} created, {skipped} skipped, {invalid} invalid")
        return True, (f"Book import finished: {created} created, {skipped} skipped "
                      f"(already exist or no ID), {invalid} invalid.")


data_io_service = DataIOService()
