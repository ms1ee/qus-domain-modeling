"""Import and export of user and book data in CSV and JSON formats."""
import csv
import json
import os
import re
from datetime import datetime

from config.settings import FILE_PATHS
from services.book_service import book_service
from services.user_service import user_service
from utils.logger import log_error, log_operation
from utils.validators import clean_text


def _norm_key(key):
    return re.sub(r"[\s_\-]", "", str(key)).lower()


def _norm_record(record):
    return {_norm_key(k): ("" if v is None else str(v).strip()) for k, v in record.items()}


def _pick(record, *names):
    for name in names:
        value = record.get(name)
        if value not in (None, ""):
            return value
    return ""


def _to_int(text):
    if text in (None, ""):
        return 0
    try:
        return int(text)
    except ValueError:
        return -1


class DataIOService:
    def _default_path(self, name, extension):
        folder = FILE_PATHS["export_dir"]
        os.makedirs(folder, exist_ok=True)
        stamp = datetime.now().strftime("%Y%m%d_%H%M%S")
        return os.path.join(folder, f"{name}_{stamp}.{extension}")

    # ----- export -----------------------------------------------------------
    def export_users_csv(self, file_path=None):
        """Export user data as CSV (password hashes are never exported)."""
        path = clean_text(file_path) or self._default_path("users", "csv")
        users = user_service.get_all_users()
        try:
            with open(path, "w", newline="", encoding="utf-8-sig") as handle:
                writer = csv.writer(handle)
                writer.writerow(["StudentId", "Name", "IsAdmin", "tel", "CreateTime"])
                for user in users:
                    writer.writerow([user.studentId, user.name, user.isAdmin,
                                     user.tel or "", user.createTime or ""])
        except (OSError, csv.Error) as exc:
            log_error("EXPORT_USERS", str(exc))
            return False, f"Export failed: {exc}"
        log_operation("EXPORT_USERS", "admin", f"{len(users)} records to {path}")
        return True, f"Exported {len(users)} user record(s) (passwords excluded) to {path}"

    def export_books_json(self, file_path=None):
        """Export book data as JSON."""
        path = clean_text(file_path) or self._default_path("books", "json")
        books = [book.to_dict() for book in book_service.get_all_books()]
        try:
            with open(path, "w", encoding="utf-8") as handle:
                json.dump(books, handle, ensure_ascii=False, indent=2, default=str)
        except (OSError, TypeError, ValueError) as exc:
            log_error("EXPORT_BOOKS", str(exc))
            return False, f"Export failed: {exc}"
        log_operation("EXPORT_BOOKS", "admin", f"{len(books)} records to {path}")
        return True, f"Exported {len(books)} book record(s) to {path}"

    # ----- import -----------------------------------------------------------
    def _read_records(self, path):
        extension = os.path.splitext(path)[1].lower()
        if extension == ".json":
            with open(path, "r", encoding="utf-8-sig") as handle:
                data = json.load(handle)
            if isinstance(data, dict):
                lists = [value for value in data.values() if isinstance(value, list)]
                data = lists[0] if lists else []
            if not isinstance(data, list):
                raise ValueError("JSON file must contain a list of records.")
            records = [item for item in data if isinstance(item, dict)]
        elif extension == ".csv":
            with open(path, "r", encoding="utf-8-sig", newline="") as handle:
                records = list(csv.DictReader(handle))
        else:
            raise ValueError("Unsupported file type. Use a .json or .csv file.")
        return [_norm_record(record) for record in records]

    def _load(self, path):
        try:
            return self._read_records(path), None
        except FileNotFoundError:
            return None, f"File not found: {path}"
        except PermissionError:
            return None, f"Permission denied: {path}"
        except (OSError, ValueError, csv.Error) as exc:
            log_error("IMPORT_READ", str(exc))
            return None, f"Cannot read file: {exc}"

    def import_books(self, file_path):
        path = clean_text(file_path)
        if not path:
            return False, "No file path given."
        records, error = self._load(path)
        if error:
            return False, error
        if not records:
            return False, "No records found in the file."
        added, problems = 0, []
        for index, record in enumerate(records, start=1):
            ok, message = book_service.add_book(
                book_name=_pick(record, "bookname", "title"),
                book_id=_pick(record, "bookid", "isbn", "id"),
                auth=_pick(record, "auth", "author"),
                category=_pick(record, "category") or None,
                publisher=_pick(record, "publisher") or None,
                publish_time=_pick(record, "publishtime", "publishdate") or None,
                num_storage=_to_int(_pick(record, "numstorage", "stock", "quantity")),
            )
            if ok:
                added += 1
            elif len(problems) < 10:
                problems.append(f"Record {index}: {message}")
        summary = f"Imported {added} of {len(records)} book record(s)."
        if problems:
            summary += " Problems: " + " | ".join(problems)
        log_operation("IMPORT_BOOKS", "admin", summary)
        return True, summary

    def import_users(self, file_path):
        path = clean_text(file_path)
        if not path:
            return False, "No file path given."
        records, error = self._load(path)
        if error:
            return False, error
        if not records:
            return False, "No records found in the file."
        added, problems = 0, []
        for index, record in enumerate(records, start=1):
            sid = _pick(record, "studentid", "student_id", "id")
            ok, message = user_service.register_user(
                sid,
                _pick(record, "name"),
                _pick(record, "password"),
                _pick(record, "tel", "contact", "phone", "email") or None,
            )
            if ok:
                added += 1
                flag = str(_pick(record, "isadmin", "admin")).lower()
                if flag in ("1", "true", "yes", "y", "admin"):
                    user_service.set_permission(sid, True)
            elif len(problems) < 10:
                problems.append(f"Record {index}: {message}")
        summary = f"Imported {added} of {len(records)} user record(s)."
        if problems:
            summary += " Problems: " + " | ".join(problems)
        log_operation("IMPORT_USERS", "admin", summary)
        return True, summary


data_io_service = DataIOService()
