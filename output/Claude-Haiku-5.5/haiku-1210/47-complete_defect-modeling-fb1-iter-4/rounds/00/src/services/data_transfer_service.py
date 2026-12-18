"""Import and export of users and books in JSON and CSV formats."""
import csv
import json
import os
import re
import sqlite3
from datetime import datetime

from config.settings import FILE_PATHS
from services.auth_service import auth_service
from services.book_service import book_service
from services.user_service import user_service
from utils.encrypt import encryptor
from utils.logger import log_error, log_operation
from utils.validators import validator

HASH_PATTERN = re.compile(r"[0-9a-fA-F]{32}")


class DataTransferService:
    # Password hashes are intentionally not exported.
    USER_EXPORT_FIELDS = ["StudentId", "Name", "IsAdmin", "tel", "CreateTime", "UpdateTime"]

    def _operator(self):
        return auth_service.current_user

    def _default_path(self, name, extension):
        os.makedirs(FILE_PATHS["export_dir"], exist_ok=True)
        stamp = datetime.now().strftime("%Y%m%d_%H%M%S")
        return os.path.join(FILE_PATHS["export_dir"], f"{name}_{stamp}.{extension}")

    def export_users_csv(self, file_path=None):
        """Export user data (without password hashes) as CSV. Returns path or None."""
        try:
            path = file_path or self._default_path("users_export", "csv")
            users = user_service.get_all_users()
            with open(path, "w", newline="", encoding="utf-8-sig") as handle:
                writer = csv.DictWriter(handle, fieldnames=self.USER_EXPORT_FIELDS)
                writer.writeheader()
                for user in users:
                    writer.writerow({
                        "StudentId": user.student_id,
                        "Name": user.name,
                        "IsAdmin": user.is_admin,
                        "tel": user.tel or "",
                        "CreateTime": user.create_time or "",
                        "UpdateTime": user.update_time or "",
                    })
            log_operation("EXPORT_USERS", self._operator(), f"exported {len(users)} users to {path}")
            return path
        except (OSError, sqlite3.Error, csv.Error) as exc:
            log_error("EXPORT_USERS", str(exc))
            return None

    def export_books_json(self, file_path=None):
        """Export book data as JSON. Returns path or None."""
        try:
            path = file_path or self._default_path("books_export", "json")
            books = [book.to_dict() for book in book_service.get_all_books()]
            with open(path, "w", encoding="utf-8") as handle:
                json.dump(books, handle, ensure_ascii=False, indent=2)
            log_operation("EXPORT_BOOKS", self._operator(), f"exported {len(books)} books to {path}")
            return path
        except (OSError, sqlite3.Error, TypeError, ValueError) as exc:
            log_error("EXPORT_BOOKS", str(exc))
            return None

    @staticmethod
    def _normalize(record):
        result = {}
        for key, value in record.items():
            if key is None:
                continue
            norm_key = str(key).strip().lower().replace("_", "").replace(" ", "")
            if value is None:
                text = ""
            else:
                text = value.strip() if isinstance(value, str) else str(value)
            result[norm_key] = text
        return result

    @staticmethod
    def _value(norm, *keys):
        for key in keys:
            if norm.get(key):
                return norm[key]
        return ""

    @staticmethod
    def _parse_flag(value):
        return 1 if str(value).strip().lower() in ("1", "true", "yes", "y", "admin") else 0

    def _load_records(self, file_path, section):
        if not file_path or not os.path.isfile(file_path):
            raise FileNotFoundError(f"File not found: {file_path}")
        extension = os.path.splitext(file_path)[1].lower()
        if extension == ".json":
            with open(file_path, "r", encoding="utf-8-sig") as handle:
                data = json.load(handle)
            if isinstance(data, dict):
                for key in (section, "records", "data"):
                    if isinstance(data.get(key), list):
                        data = data[key]
                        break
                else:
                    raise ValueError(f"JSON structure not recognised: expected a list or a '{section}' key.")
            if not isinstance(data, list):
                raise ValueError("JSON must contain a list of records.")
            return [record for record in data if isinstance(record, dict)]
        if extension == ".csv":
            with open(file_path, "r", newline="", encoding="utf-8-sig") as handle:
                reader = csv.DictReader(handle)
                return [dict(row) for row in reader]
        raise ValueError("Unsupported file type. Use a .json or .csv file.")

    @staticmethod
    def _file_error_message(exc):
        if isinstance(exc, FileNotFoundError):
            return "File not found. Check the path and try again."
        if isinstance(exc, PermissionError):
            return "Permission denied while reading the file."
        if isinstance(exc, json.JSONDecodeError):
            return "The file is not valid JSON."
        if isinstance(exc, UnicodeDecodeError):
            return "The file encoding is not valid UTF-8."
        if isinstance(exc, csv.Error):
            return "The file is not a valid CSV file."
        if isinstance(exc, ValueError):
            return str(exc)
        if isinstance(exc, OSError):
            return "The file could not be read."
        return "Unexpected error while reading the file."

    def _summarise(self, added, failed, kind):
        message = f"Import finished: {added} {kind} added, {len(failed)} failed."
        if failed:
            message += " First errors: " + "; ".join(failed[:5])
        return message

    def import_books_file(self, file_path):
        """Import books from a JSON or CSV file. Returns (success, message)."""
        try:
            records = self._load_records(file_path, "books")
        except (OSError, ValueError, csv.Error) as exc:
            log_error("IMPORT_BOOKS", str(exc))
            return False, self._file_error_message(exc)
        added, failed = 0, []
        for index, record in enumerate(records, start=1):
            norm = self._normalize(record)
            ok, message = book_service.add_book(
                book_name=self._value(norm, "bookname", "title"),
                book_id=self._value(norm, "bookid", "id", "isbn"),
                auth=self._value(norm, "auth", "author"),
                category=self._value(norm, "category") or None,
                publisher=self._value(norm, "publisher") or None,
                publish_time=self._value(norm, "publishtime") or None,
                num_storage=self._value(norm, "numstorage", "stock", "storage") or 0,
            )
            if ok:
                added += 1
            else:
                failed.append(f"record {index}: {message}")
        log_operation("IMPORT_BOOKS", self._operator(), f"file={file_path} added={added} failed={len(failed)}")
        return added > 0, self._summarise(added, failed, "book(s)")

    def import_users_file(self, file_path):
        """Import users from a JSON or CSV file. Passwords may be plaintext or 32-char MD5 hashes."""
        try:
            records = self._load_records(file_path, "users")
        except (OSError, ValueError, csv.Error) as exc:
            log_error("IMPORT_USERS", str(exc))
            return False, self._file_error_message(exc)
        added, failed = 0, []
        for index, record in enumerate(records, start=1):
            norm = self._normalize(record)
            student_id = self._value(norm, "studentid", "id")
            name = self._value(norm, "name")
            tel = self._value(norm, "tel", "contact") or None
            password = self._value(norm, "password", "passwordhash", "md5")
            if not password:
                failed.append(f"record {index}: password is missing")
                continue
            if HASH_PATTERN.fullmatch(password):
                password_hash = password.lower()
            else:
                ok, message = validator.validate_password(password)
                if not ok:
                    failed.append(f"record {index}: {message}")
                    continue
                password_hash = encryptor.md5_hash(password)
            ok, message = user_service.import_user(
                student_id, name, password_hash, self._parse_flag(self._value(norm, "isadmin", "admin")), tel)
            if ok:
                added += 1
            else:
                failed.append(f"record {index}: {message}")
        log_operation("IMPORT_USERS", self._operator(), f"file={file_path} added={added} failed={len(failed)}")
        return added > 0, self._summarise(added, failed, "user(s)")


data_transfer_service = DataTransferService()
