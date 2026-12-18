"""Import and export of user and book data (JSON and CSV)."""

import csv
import json
import os
from datetime import datetime

from config.settings import FILE_PATHS, ensure_directories
from services.book_service import book_service
from services.user_service import user_service
from utils.database import DatabaseError, db_manager
from utils.encrypt import encryptor
from utils.logger import log_error, log_operation
from utils.validators import validator

USER_EXPORT_FIELDS = ["StudentId", "Name", "IsAdmin", "tel", "CreateTime", "UpdateTime"]
BOOK_EXPORT_FIELDS = ["BookName", "BookId", "Auth", "Category", "Publisher", "PublishTime",
                      "NumStorage", "NumCanBorrow", "NumBookinged"]


def _default_path(prefix, extension):
    ensure_directories()
    stamp = datetime.now().strftime("%Y%m%d_%H%M%S")
    return os.path.join(FILE_PATHS["export_dir"], f"{prefix}_{stamp}.{extension}")


def _normalize(record):
    cleaned = {}
    for key, value in record.items():
        if key is None:
            continue
        cleaned[str(key).strip()] = value.strip() if isinstance(value, str) else value
    return cleaned


def _field(record, *names):
    for name in names:
        value = record.get(name)
        if value is not None and str(value).strip() != "":
            return str(value).strip()
    return ""


def _flag(value):
    return str(value).strip().lower() in ("1", "true", "yes", "y", "admin")


class DataIOService:
    # ----- export ------------------------------------------------------------
    def export_users_csv(self, path=None):
        """Export user data (without password hashes) as CSV. Returns the path or None."""
        try:
            rows = db_manager.execute_query(
                "SELECT StudentId, Name, IsAdmin, tel, CreateTime, UpdateTime FROM user ORDER BY StudentId"
            )
            target = path or _default_path("users", "csv")
            os.makedirs(os.path.dirname(os.path.abspath(target)), exist_ok=True)
            with open(target, "w", newline="", encoding="utf-8-sig") as handle:
                writer = csv.DictWriter(handle, fieldnames=USER_EXPORT_FIELDS, extrasaction="ignore")
                writer.writeheader()
                writer.writerows(rows)
            log_operation("EXPORT", None, f"users exported to {target}")
            return target
        except (OSError, csv.Error, DatabaseError) as exc:
            log_error("export_users_csv", f"{type(exc).__name__}: {exc}")
            return None

    def _book_rows(self):
        return db_manager.execute_query(
            "SELECT BookName, BookId, Auth, Category, Publisher, PublishTime, NumStorage, "
            "NumCanBorrow, NumBookinged FROM book ORDER BY BookId"
        )

    def export_books_json(self, path=None):
        """Export book data as JSON. Returns the path or None."""
        try:
            rows = self._book_rows()
            target = path or _default_path("books", "json")
            os.makedirs(os.path.dirname(os.path.abspath(target)), exist_ok=True)
            with open(target, "w", encoding="utf-8") as handle:
                json.dump(rows, handle, ensure_ascii=False, indent=2)
            log_operation("EXPORT", None, f"books exported to {target}")
            return target
        except (OSError, DatabaseError, TypeError, ValueError) as exc:
            log_error("export_books_json", f"{type(exc).__name__}: {exc}")
            return None

    def export_books_csv(self, path=None):
        """Export book data as CSV. Returns the path or None."""
        try:
            rows = self._book_rows()
            target = path or _default_path("books", "csv")
            os.makedirs(os.path.dirname(os.path.abspath(target)), exist_ok=True)
            with open(target, "w", newline="", encoding="utf-8-sig") as handle:
                writer = csv.DictWriter(handle, fieldnames=BOOK_EXPORT_FIELDS, extrasaction="ignore")
                writer.writeheader()
                writer.writerows(rows)
            log_operation("EXPORT", None, f"books exported to {target}")
            return target
        except (OSError, csv.Error, DatabaseError) as exc:
            log_error("export_books_csv", f"{type(exc).__name__}: {exc}")
            return None

    # ----- import ------------------------------------------------------------
    def _load_records(self, path):
        lower = path.lower()
        if not (lower.endswith(".json") or lower.endswith(".csv")):
            raise ValueError("Unsupported file type. Use a .json or .csv file.")
        with open(path, "r", encoding="utf-8-sig", newline="") as handle:
            if lower.endswith(".json"):
                data = json.load(handle)
                if isinstance(data, dict):
                    for key in ("users", "books", "records", "data"):
                        if isinstance(data.get(key), list):
                            data = data[key]
                            break
                    else:
                        raise ValueError("JSON file must contain a list of records.")
                if not isinstance(data, list):
                    raise ValueError("JSON file must contain a list of records.")
                return [_normalize(item) for item in data if isinstance(item, dict)]
            return [_normalize(row) for row in csv.DictReader(handle)]

    def import_users(self, path):
        """Import users from JSON or CSV. Passwords in the file are hashed on import."""
        try:
            records = self._load_records(path)
        except FileNotFoundError:
            return False, f"File not found: {path}"
        except PermissionError:
            return False, f"Permission denied when reading: {path}"
        except (OSError, ValueError, csv.Error) as exc:
            log_error("import_users", f"{type(exc).__name__}: {exc}")
            return False, f"Could not read the file: {exc}"
        if not records:
            return False, "No records were found in the file."
        added = skipped = invalid = 0
        errors = []
        for record in records:
            sid = _field(record, "StudentId", "student_id")
            if sid and user_service.get_user_by_id(sid):
                skipped += 1
                continue
            ok, msg = user_service.register_user(
                sid,
                _field(record, "Name", "name"),
                _field(record, "Password", "password"),
                _field(record, "tel", "Tel", "contact") or None,
            )
            if not ok:
                invalid += 1
                if len(errors) < 3:
                    errors.append(f"{sid or '(blank)'}: {msg}")
                continue
            added += 1
            if _flag(record.get("IsAdmin", record.get("is_admin", 0))):
                try:
                    db_manager.execute_update("UPDATE user SET IsAdmin = 1 WHERE StudentId = ?", (sid,))
                except DatabaseError:
                    pass
        summary = f"User import finished: {added} added, {skipped} already existed, {invalid} invalid."
        if errors:
            summary += " Examples: " + "; ".join(errors)
        log_operation("IMPORT", None, f"users from {path}: added={added}")
        return True, summary

    def import_books(self, path):
        """Import books from JSON or CSV. Existing book IDs are merged (stock is added)."""
        try:
            records = self._load_records(path)
        except FileNotFoundError:
            return False, f"File not found: {path}"
        except PermissionError:
            return False, f"Permission denied when reading: {path}"
        except (OSError, ValueError, csv.Error) as exc:
            log_error("import_books", f"{type(exc).__name__}: {exc}")
            return False, f"Could not read the file: {exc}"
        if not records:
            return False, "No records were found in the file."
        added = merged = invalid = 0
        errors = []
        for record in records:
            bid = _field(record, "BookId", "book_id")
            stock_text = _field(record, "NumStorage", "num_storage", "stock") or "0"
            ok, msg = validator.validate_stock(stock_text)
            if not ok:
                invalid += 1
                if len(errors) < 3:
                    errors.append(f"{bid or '(blank)'}: {msg}")
                continue
            stock = int(stock_text)
            if bid and book_service.get_book_by_id(bid):
                if stock > 0:
                    book_service.merge_stock(bid, stock)
                merged += 1
                continue
            ok, msg = book_service.add_book(
                _field(record, "BookName", "book_name", "title"),
                bid,
                _field(record, "Auth", "auth", "author"),
                _field(record, "Category", "category") or None,
                _field(record, "Publisher", "publisher") or None,
                _field(record, "PublishTime", "publish_time") or None,
                stock,
            )
            if ok:
                added += 1
            else:
                invalid += 1
                if len(errors) < 3:
                    errors.append(f"{bid or '(blank)'}: {msg}")
        summary = f"Book import finished: {added} added, {merged} merged into existing books, {invalid} invalid."
        if errors:
            summary += " Examples: " + "; ".join(errors)
        log_operation("IMPORT", None, f"books from {path}: added={added}, merged={merged}")
        return True, summary


data_io_service = DataIOService()
