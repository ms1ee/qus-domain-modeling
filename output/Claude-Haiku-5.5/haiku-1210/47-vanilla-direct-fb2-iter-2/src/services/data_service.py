"""Data import and export: users to CSV, books to JSON, import of JSON/CSV files."""
import csv
import json
import os
import re

from config.settings import FILE_PATHS
from services.auth_service import auth_service
from services.book_service import book_service
from utils.database import db_manager
from utils.encrypt import encryptor
from utils.logger import log_error, log_operation
from utils.validators import validator

USER_EXPORT_FIELDS = ["StudentId", "Name", "IsAdmin", "tel", "CreateTime", "UpdateTime"]
HASH_RE = re.compile(r"[0-9a-fA-F]{32}")


def _actor():
    return auth_service.current_student_id() or "anonymous"


def default_export_path(file_name):
    return os.path.join(FILE_PATHS["export_dir"], file_name)


class DataService:
    """Import and export helpers. All methods return (bool success, str message)."""

    def export_users_csv(self, path=None):
        path = path or default_export_path("users.csv")
        try:
            users = db_manager.execute_query(
                f"SELECT {', '.join(USER_EXPORT_FIELDS)} FROM user ORDER BY StudentId"
            )
            directory = os.path.dirname(os.path.abspath(path))
            os.makedirs(directory, exist_ok=True)
            with open(path, "w", newline="", encoding="utf-8") as fh:
                writer = csv.DictWriter(fh, fieldnames=USER_EXPORT_FIELDS)
                writer.writeheader()
                writer.writerows(users)
            log_operation("EXPORT", _actor(), f"exported {len(users)} users to {path}")
            return True, f"Exported {len(users)} user(s) to {path}."
        except PermissionError:
            return False, "Permission denied while writing the export file."
        except OSError as exc:
            log_error("EXPORT_USERS", str(exc))
            return False, f"File error while exporting users: {exc.strerror or exc}"

    def export_books_json(self, path=None):
        path = path or default_export_path("books.json")
        try:
            books = book_service.get_all_books()
            directory = os.path.dirname(os.path.abspath(path))
            os.makedirs(directory, exist_ok=True)
            with open(path, "w", encoding="utf-8") as fh:
                json.dump(books, fh, ensure_ascii=False, indent=2)
            log_operation("EXPORT", _actor(), f"exported {len(books)} books to {path}")
            return True, f"Exported {len(books)} book(s) to {path}."
        except PermissionError:
            return False, "Permission denied while writing the export file."
        except OSError as exc:
            log_error("EXPORT_BOOKS", str(exc))
            return False, f"File error while exporting books: {exc.strerror or exc}"

    @staticmethod
    def _load_records(path):
        extension = os.path.splitext(path)[1].lower()
        if extension == ".json":
            with open(path, "r", encoding="utf-8") as fh:
                data = json.load(fh)
            if isinstance(data, list):
                return data
            if isinstance(data, dict):
                merged = []
                for value in data.values():
                    if isinstance(value, list):
                        merged.extend(value)
                return merged
            raise ValueError("JSON root must be a list or an object containing lists.")
        if extension == ".csv":
            with open(path, "r", encoding="utf-8-sig", newline="") as fh:
                return list(csv.DictReader(fh))
        raise ValueError("Unsupported file type. Use a .json or .csv file.")

    def _import_user(self, norm):
        student_id = norm.get("studentid", "")
        name = norm.get("name", "")
        password = norm.get("password", "")
        tel = norm.get("tel") or None
        is_admin = 1 if norm.get("isadmin", "0").lower() in ("1", "true", "yes") else 0
        if not validator.validate_student_id(student_id)[0]:
            return False
        if not validator.validate_name(name)[0] or not validator.validate_tel(tel)[0]:
            return False
        if not password:
            return False
        if HASH_RE.fullmatch(password):
            hashed = password.lower()  # already an MD5 hash (e.g. from a backup file)
        else:
            if not validator.validate_password(password)[0]:
                return False
            hashed = encryptor.md5_hash(password)
        try:
            with db_manager.transaction() as cur:
                cur.execute("SELECT 1 FROM user WHERE StudentId = ?", (student_id,))
                if cur.fetchone() is not None:
                    return False
                cur.execute(
                    "INSERT INTO user (StudentId, Name, Password, IsAdmin, tel) VALUES (?, ?, ?, ?, ?)",
                    (student_id, name, hashed, is_admin, tel),
                )
            return True
        except Exception as exc:
            log_error("IMPORT_USER", str(exc))
            return False

    @staticmethod
    def _import_book(norm):
        ok, _ = book_service.add_book(
            book_name=norm.get("bookname", ""),
            book_id=norm.get("bookid", ""),
            auth=norm.get("auth", ""),
            category=norm.get("category") or None,
            publisher=norm.get("publisher") or None,
            publish_time=norm.get("publishtime") or None,
            num_storage=norm.get("numstorage") or 0,
        )
        return ok

    def import_file(self, path):
        """Import users or books from a JSON or CSV file. Records are detected by their fields."""
        try:
            records = self._load_records(path)
        except FileNotFoundError:
            return False, f"File not found: {path}"
        except PermissionError:
            return False, "Permission denied while reading the file."
        except (json.JSONDecodeError, csv.Error, UnicodeDecodeError, ValueError) as exc:
            return False, f"Could not parse the file: {exc}"
        except OSError as exc:
            return False, f"File error: {exc.strerror or exc}"
        if not records:
            return False, "The file contains no records."

        users_ok = books_ok = skipped = 0
        for record in records:
            if not isinstance(record, dict):
                skipped += 1
                continue
            norm = {str(k).strip().lower(): ("" if v is None else str(v).strip()) for k, v in record.items()}
            if "studentid" in norm:
                if self._import_user(norm):
                    users_ok += 1
                else:
                    skipped += 1
            elif "bookid" in norm:
                if self._import_book(norm):
                    books_ok += 1
                else:
                    skipped += 1
            else:
                skipped += 1
        log_operation("IMPORT", _actor(), f"file={path} users={users_ok} books={books_ok} skipped={skipped}")
        return True, (f"Import finished: {users_ok} user(s) and {books_ok} book(s) imported, "
                      f"{skipped} record(s) skipped.")


data_service = DataService()
