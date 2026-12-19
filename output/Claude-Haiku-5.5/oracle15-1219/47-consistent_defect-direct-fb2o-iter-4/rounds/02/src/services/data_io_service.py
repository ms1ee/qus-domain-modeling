"""Batch import and export of user and book data (JSON and CSV)."""
import csv
import json
import os
import re
from datetime import datetime

from config.settings import FILE_PATHS
from services.auth_service import auth_service
from utils.database import DatabaseError, db_manager
from utils.encrypt import encryptor
from utils.logger import log_error, log_operation
from utils.validators import validator

USER_EXPORT_FIELDS = ["StudentId", "Name", "Password", "IsAdmin", "tel"]
BOOK_EXPORT_FIELDS = ["BookName", "BookId", "Auth", "Category", "Publisher", "PublishTime", "NumStorage"]


def _actor():
    return auth_service.current_user["StudentId"] if auth_service.current_user else "system"


def _export_path(prefix, extension):
    os.makedirs(FILE_PATHS["export_dir"], exist_ok=True)
    stamp = datetime.now().strftime("%Y%m%d_%H%M%S")
    return os.path.join(FILE_PATHS["export_dir"], f"{prefix}_{stamp}.{extension}")


def _pick(record, *keys):
    for key in keys:
        if key in record and record[key] is not None:
            return str(record[key]).strip()
    return ""


class DataIOService:
    """Exports users (CSV, password hashes only) and books (JSON); imports users and books."""

    def export_users_csv(self, path=None):
        """Export user accounts to CSV. Passwords are exported as MD5 hashes, never plaintext."""
        try:
            users = db_manager.execute_query(
                "SELECT StudentId, Name, Password, IsAdmin, tel FROM user ORDER BY StudentId"
            )
            target = path or _export_path("users", "csv")
            with open(target, "w", newline="", encoding="utf-8-sig") as handle:
                writer = csv.DictWriter(handle, fieldnames=USER_EXPORT_FIELDS)
                writer.writeheader()
                for user in users:
                    writer.writerow({key: user.get(key) for key in USER_EXPORT_FIELDS})
        except (DatabaseError, OSError, csv.Error) as exc:
            log_error("EXPORT_USERS", f"{type(exc).__name__}: {exc}")
            return None
        log_operation("EXPORT_USERS", _actor(), f"Users exported to {target}")
        return target

    def export_books_json(self, path=None):
        """Export book records to JSON. Returns the file path, or None on failure."""
        try:
            books = db_manager.execute_query(
                "SELECT BookName, BookId, Auth, Category, Publisher, PublishTime, NumStorage FROM book ORDER BY BookId"
            )
            target = path or _export_path("books", "json")
            with open(target, "w", encoding="utf-8") as handle:
                json.dump(books, handle, ensure_ascii=False, indent=2)
        except (DatabaseError, OSError, TypeError, ValueError) as exc:
            log_error("EXPORT_BOOKS", f"{type(exc).__name__}: {exc}")
            return None
        log_operation("EXPORT_BOOKS", _actor(), f"Books exported to {target}")
        return target

    def _load_records(self, path):
        """Load records from a JSON or CSV file. Returns (records, error_message)."""
        if not path or not os.path.isfile(path):
            return None, "File not found. Please check the path."
        extension = os.path.splitext(path)[1].lower()
        try:
            with open(path, "r", encoding="utf-8-sig", newline="") as handle:
                if extension == ".json":
                    data = json.load(handle)
                    if isinstance(data, dict):
                        for key in ("users", "books", "records", "data"):
                            if isinstance(data.get(key), list):
                                data = data[key]
                                break
                    if not isinstance(data, list):
                        return None, "JSON file must contain a list of records."
                    return [item for item in data if isinstance(item, dict)], ""
                if extension == ".csv":
                    reader = csv.DictReader(handle)
                    return [dict(row) for row in reader], ""
            return None, "Unsupported file format. Use .json or .csv."
        except FileNotFoundError:
            return None, "File not found. Please check the path."
        except PermissionError:
            return None, "Permission denied while reading the file."
        except (ValueError, csv.Error) as exc:
            return None, f"The file could not be parsed: {exc}"
        except OSError as exc:
            return None, f"File error: {exc}"

    def import_users(self, path):
        """Import users from JSON or CSV. Existing student IDs are skipped."""
        records, error = self._load_records(path)
        if records is None:
            return False, error
        imported = skipped = 0
        problems = []
        for index, record in enumerate(records, start=1):
            sid = _pick(record, "StudentId", "student_id", "id")
            name = _pick(record, "Name", "name")
            raw_password = _pick(record, "Password", "password")
            is_admin_text = _pick(record, "IsAdmin", "is_admin", "role").lower()
            tel = _pick(record, "tel", "Tel", "contact") or None
            ok, msg = validator.validate_student_id(sid)
            if not ok:
                problems.append(f"record {index}: {msg}")
                continue
            ok, msg = validator.validate_name(name)
            if not ok:
                problems.append(f"record {index}: {msg}")
                continue
            if re.fullmatch(r"[0-9a-fA-F]{32}", raw_password):
                stored = raw_password.lower()
            else:
                ok, msg = validator.validate_password(raw_password)
                if not ok:
                    problems.append(f"record {index}: {msg}")
                    continue
                stored = encryptor.md5_hash(raw_password)
            if tel is not None:
                ok, msg = validator.validate_tel(tel)
                if not ok:
                    problems.append(f"record {index}: {msg}")
                    continue
            is_admin = 1 if is_admin_text in ("1", "true", "yes", "admin") else 0
            try:
                exists = db_manager.execute_query("SELECT StudentId FROM user WHERE StudentId = ?", (sid,))
                if exists:
                    skipped += 1
                    continue
                db_manager.execute_update(
                    "INSERT INTO user (StudentId, Name, Password, IsAdmin, tel) VALUES (?, ?, ?, ?, ?)",
                    (sid, name, stored, is_admin, tel),
                )
                imported += 1
            except DatabaseError as exc:
                problems.append(f"record {index}: {exc}")
        log_operation("IMPORT_USERS", _actor(), f"File {path}: imported={imported}, skipped={skipped}")
        return True, self._summary("users", imported, skipped, problems)

    def import_books(self, path):
        """Import books from JSON or CSV. Existing book IDs are skipped."""
        records, error = self._load_records(path)
        if records is None:
            return False, error
        imported = skipped = 0
        problems = []
        for index, record in enumerate(records, start=1):
            name = _pick(record, "BookName", "title", "book_name")
            bid = _pick(record, "BookId", "book_id", "id")
            author = _pick(record, "Auth", "author", "auth")
            category = _pick(record, "Category", "category")
            publisher = _pick(record, "Publisher", "publisher")
            pdate = _pick(record, "PublishTime", "publish_time", "date")
            stock_text = _pick(record, "NumStorage", "stock", "num_storage") or "0"
            checks = [
                validator.validate_book_name(name),
                validator.validate_book_id(bid),
                validator.validate_author(author),
                validator.validate_category(category),
                validator.validate_publisher(publisher),
                validator.validate_quantity(stock_text),
            ]
            if pdate:
                checks.append(validator.validate_date(pdate))
            failed = next((msg for ok, msg in checks if not ok), None)
            if failed:
                problems.append(f"record {index}: {failed}")
                continue
            stock = int(stock_text)
            try:
                exists = db_manager.execute_query("SELECT BookId FROM book WHERE BookId = ?", (bid,))
                if exists:
                    skipped += 1
                    continue
                db_manager.execute_update(
                    "INSERT INTO book (BookName, BookId, Auth, Category, Publisher, PublishTime, "
                    "NumStorage, NumCanBorrow, NumBookinged) VALUES (?, ?, ?, ?, ?, ?, ?, ?, 0)",
                    (name, bid, author, category or None, publisher or None, pdate or None, stock, stock),
                )
                imported += 1
            except DatabaseError as exc:
                problems.append(f"record {index}: {exc}")
        log_operation("IMPORT_BOOKS", _actor(), f"File {path}: imported={imported}, skipped={skipped}")
        return True, self._summary("books", imported, skipped, problems)

    @staticmethod
    def _summary(kind, imported, skipped, problems):
        lines = [f"Import of {kind} finished: {imported} imported, {skipped} skipped (already exist), {len(problems)} rejected."]
        for problem in problems[:10]:
            lines.append(f"  - {problem}")
        if len(problems) > 10:
            lines.append(f"  ... and {len(problems) - 10} more problems.")
        return "\n".join(lines)


data_io_service = DataIOService()
