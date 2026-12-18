"""Import and export of user and book data in JSON and CSV formats."""
import csv
import json
import os
import re
from datetime import datetime

from config.settings import FILE_PATHS, ensure_directories
from services.book_service import book_service
from services.user_service import user_service
from utils.logger import log_error, log_operation

BOOK_ALIASES = {
    "bookname": "book_name", "title": "book_name",
    "bookid": "book_id", "id": "book_id", "isbn": "book_id",
    "auth": "auth", "author": "auth",
    "category": "category",
    "publisher": "publisher",
    "publishtime": "publish_time", "publicationtime": "publish_time", "publishdate": "publish_time",
    "numstorage": "num_storage", "stock": "num_storage", "quantity": "num_storage",
}

USER_ALIASES = {
    "studentid": "student_id", "id": "student_id",
    "name": "name",
    "password": "password",
    "tel": "tel", "contact": "tel", "phone": "tel",
    "isadmin": "is_admin", "admin": "is_admin",
}


class DataIOService:
    @staticmethod
    def _default_path(prefix, extension):
        ensure_directories()
        stamp = datetime.now().strftime("%Y%m%d_%H%M%S")
        return os.path.join(FILE_PATHS["export_dir"], f"{prefix}_{stamp}.{extension}")

    @staticmethod
    def _file_error(exc):
        if isinstance(exc, FileNotFoundError):
            return "File or directory not found."
        if isinstance(exc, PermissionError):
            return "Permission denied while accessing the file."
        return f"File operation failed: {exc}"

    # ----- export ----------------------------------------------------------
    def export_users_csv(self, path=None):
        """Export user accounts to CSV (passwords are never exported)."""
        try:
            target = path or self._default_path("users", "csv")
            users = user_service.get_all_users()
            fields = ["StudentId", "Name", "IsAdmin", "tel", "CreateTime", "UpdateTime"]
            with open(target, "w", newline="", encoding="utf-8") as handle:
                writer = csv.DictWriter(handle, fieldnames=fields, extrasaction="ignore")
                writer.writeheader()
                for user in users:
                    writer.writerow(user)
        except OSError as exc:
            log_error("export_users_csv", str(exc))
            return False, self._file_error(exc)
        log_operation("EXPORT_USERS", "system", f"{len(users)} users exported to {target}")
        return True, f"Exported {len(users)} user(s) to {target}. Passwords were not exported."

    def export_books_json(self, path=None):
        """Export the book catalogue to JSON."""
        try:
            target = path or self._default_path("books", "json")
            books = book_service.get_all_books()
            records = [
                {
                    "BookName": b["BookName"], "BookId": b["BookId"], "Auth": b["Auth"],
                    "Category": b["Category"], "Publisher": b["Publisher"],
                    "PublishTime": b["PublishTime"], "NumStorage": b["NumStorage"],
                    "NumCanBorrow": b["NumCanBorrow"], "NumBookinged": b["NumBookinged"],
                }
                for b in books
            ]
            with open(target, "w", encoding="utf-8") as handle:
                json.dump(records, handle, indent=2, ensure_ascii=False)
        except OSError as exc:
            log_error("export_books_json", str(exc))
            return False, self._file_error(exc)
        log_operation("EXPORT_BOOKS", "system", f"{len(records)} books exported to {target}")
        return True, f"Exported {len(records)} book(s) to {target}."

    # ----- import ----------------------------------------------------------
    @staticmethod
    def _load_records(path):
        """Read records from a JSON or CSV file. Returns (records, error_message)."""
        if not path:
            return None, "No file path was given."
        extension = os.path.splitext(path)[1].lower()
        try:
            if extension == ".json":
                with open(path, "r", encoding="utf-8-sig") as handle:
                    data = json.load(handle)
                if isinstance(data, dict):
                    for key in ("records", "books", "users", "data"):
                        if isinstance(data.get(key), list):
                            data = data[key]
                            break
                if not isinstance(data, list):
                    return None, "JSON file must contain a list of records."
                return [item if isinstance(item, dict) else {} for item in data], None
            if extension == ".csv":
                with open(path, "r", newline="", encoding="utf-8-sig") as handle:
                    return list(csv.DictReader(handle)), None
            return None, "Unsupported file type. Use a .json or .csv file."
        except FileNotFoundError:
            return None, f"File not found: {path}"
        except PermissionError:
            return None, f"Permission denied: {path}"
        except (ValueError, csv.Error) as exc:
            return None, f"Could not read the file: {exc}"
        except OSError as exc:
            return None, f"File operation failed: {exc}"

    @staticmethod
    def _normalize(record, aliases):
        result = {}
        for key, value in record.items():
            if key is None:
                continue
            normalized = re.sub(r"[\s_\-]", "", str(key)).lower()
            target = aliases.get(normalized)
            if target and target not in result:
                result[target] = "" if value is None else str(value).strip()
        return result

    def import_books(self, path):
        records, error = self._load_records(path)
        if error:
            return False, error
        added = 0
        skipped = []
        for index, record in enumerate(records, start=1):
            data = self._normalize(record, BOOK_ALIASES)
            ok, message = book_service.add_book(
                book_name=data.get("book_name", ""),
                book_id=data.get("book_id", ""),
                auth=data.get("auth", ""),
                category=data.get("category") or None,
                publisher=data.get("publisher") or None,
                publish_time=data.get("publish_time") or None,
                num_storage=data.get("num_storage") or 0,
            )
            if ok:
                added += 1
            else:
                skipped.append(f"record {index}: {message}")
        summary = f"Imported {added} book(s); {len(skipped)} skipped."
        if skipped:
            summary += "\n  " + "\n  ".join(skipped[:10])
            if len(skipped) > 10:
                summary += "\n  ..."
        log_operation("IMPORT_BOOKS", "system", f"{added} imported from {path}")
        return True, summary

    def import_users(self, path):
        records, error = self._load_records(path)
        if error:
            return False, error
        added = 0
        skipped = []
        for index, record in enumerate(records, start=1):
            data = self._normalize(record, USER_ALIASES)
            flag = data.get("is_admin", "").lower()
            is_admin = flag in ("1", "true", "yes", "y", "admin")
            ok, message = user_service.create_user(
                student_id=data.get("student_id", ""),
                name=data.get("name", ""),
                password=data.get("password", ""),
                tel=data.get("tel") or None,
                is_admin=is_admin,
            )
            if ok:
                added += 1
            else:
                skipped.append(f"record {index}: {message}")
        summary = f"Imported {added} user(s); {len(skipped)} skipped."
        if skipped:
            summary += "\n  " + "\n  ".join(skipped[:10])
            if len(skipped) > 10:
                summary += "\n  ..."
        log_operation("IMPORT_USERS", "system", f"{added} imported from {path}")
        return True, summary


data_io_service = DataIOService()
