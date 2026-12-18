"""Import and export of user and book data in JSON and CSV formats."""
import csv
import json
import os
from datetime import datetime

from config.settings import FILE_PATHS, ensure_directories
from services.book_service import book_service
from services.common import current_operator
from services.user_service import user_service
from utils.database import DatabaseError
from utils.logger import log_error, log_operation
from utils.validators import validator

USER_EXPORT_FIELDS = ["StudentId", "Name", "IsAdmin", "tel", "CreateTime"]
BOOK_EXPORT_FIELDS = ["BookName", "BookId", "Auth", "Category", "Publisher", "PublishTime",
                      "NumStorage", "NumCanBorrow", "NumBookinged"]


class DataIO:
    """Exports users (CSV) and books (JSON/CSV); imports users and books from JSON/CSV."""

    def _default_path(self, stem, extension):
        ensure_directories()
        os.makedirs(FILE_PATHS["export_dir"], exist_ok=True)
        stamp = datetime.now().strftime("%Y%m%d_%H%M%S")
        return os.path.join(FILE_PATHS["export_dir"], f"{stem}_{stamp}.{extension}")

    def export_users_csv(self, path=None):
        """Export user data (without password hashes) as CSV. Returns the file path or None."""
        try:
            rows = user_service.get_all_users()
            target = path or self._default_path("users", "csv")
            with open(target, "w", newline="", encoding="utf-8") as handle:
                writer = csv.DictWriter(handle, fieldnames=USER_EXPORT_FIELDS, extrasaction="ignore")
                writer.writeheader()
                for row in rows:
                    writer.writerow(row)
            log_operation("EXPORT", current_operator(), f"users exported to {target}")
            return target
        except (OSError, csv.Error, DatabaseError, ValueError) as exc:
            log_error("EXPORT_USERS", str(exc))
            return None

    def _export_books(self, path, fmt):
        rows = book_service.get_all_books()
        with open(path, "w", newline="", encoding="utf-8") as handle:
            if fmt == "json":
                json.dump([{k: r.get(k) for k in BOOK_EXPORT_FIELDS} for r in rows],
                          handle, ensure_ascii=False, indent=2)
            else:
                writer = csv.DictWriter(handle, fieldnames=BOOK_EXPORT_FIELDS, extrasaction="ignore")
                writer.writeheader()
                for row in rows:
                    writer.writerow(row)

    def export_books_json(self, path=None):
        try:
            target = path or self._default_path("books", "json")
            self._export_books(target, "json")
            log_operation("EXPORT", current_operator(), f"books exported to {target}")
            return target
        except (OSError, ValueError, DatabaseError) as exc:
            log_error("EXPORT_BOOKS", str(exc))
            return None

    def export_books_csv(self, path=None):
        try:
            target = path or self._default_path("books", "csv")
            self._export_books(target, "csv")
            log_operation("EXPORT", current_operator(), f"books exported to {target}")
            return target
        except (OSError, csv.Error, ValueError, DatabaseError) as exc:
            log_error("EXPORT_BOOKS", str(exc))
            return None

    @staticmethod
    def _load_records(path):
        if not os.path.isfile(path):
            raise FileNotFoundError(f"File not found: {path}")
        extension = os.path.splitext(path)[1].lower()
        if extension == ".json":
            with open(path, encoding="utf-8") as handle:
                data = json.load(handle)
            if isinstance(data, dict):
                data = data.get("users") or data.get("books") or data.get("data") or []
            if not isinstance(data, list):
                raise ValueError("JSON file must contain a list of records.")
            return [dict(item) for item in data if isinstance(item, dict)]
        if extension == ".csv":
            with open(path, newline="", encoding="utf-8-sig") as handle:
                reader = csv.DictReader(handle)
                records = []
                for row in reader:
                    cleaned = {}
                    for key, value in row.items():
                        if key is None:
                            continue
                        cleaned[key.strip()] = value.strip() if isinstance(value, str) else value
                    records.append(cleaned)
                return records
        raise ValueError("Unsupported file format. Use a .json or .csv file.")

    @staticmethod
    def _pick(record, *keys):
        for key in keys:
            value = record.get(key)
            if value not in (None, ""):
                return value
        return None

    def import_books(self, path):
        """Import books from JSON or CSV. Returns (success, message, imported_count)."""
        try:
            records = self._load_records(path)
        except (OSError, ValueError, csv.Error) as exc:
            log_error("IMPORT_BOOKS", str(exc))
            return False, f"Import failed: {exc}", 0
        if not records:
            return False, "No records found in the file.", 0

        imported, errors = 0, []
        for index, record in enumerate(records, start=1):
            stock = validator.parse_int(self._pick(record, "NumStorage", "num_storage", "stock") or 0)
            if stock is None:
                errors.append(f"row {index}: invalid stock quantity")
                continue
            ok, msg = book_service.add_book(
                book_name=self._pick(record, "BookName", "book_name", "title") or "",
                book_id=self._pick(record, "BookId", "book_id") or "",
                auth=self._pick(record, "Auth", "author") or "",
                category=self._pick(record, "Category", "category"),
                publisher=self._pick(record, "Publisher", "publisher"),
                publish_time=self._pick(record, "PublishTime", "publish_time"),
                num_storage=stock,
            )
            if ok:
                imported += 1
            else:
                errors.append(f"row {index}: {msg}")
        return self._summary("Book import", imported, errors)

    def import_users(self, path):
        """Import users from JSON or CSV. Returns (success, message, imported_count)."""
        try:
            records = self._load_records(path)
        except (OSError, ValueError, csv.Error) as exc:
            log_error("IMPORT_USERS", str(exc))
            return False, f"Import failed: {exc}", 0
        if not records:
            return False, "No records found in the file.", 0

        imported, errors = 0, []
        for index, record in enumerate(records, start=1):
            sid = self._pick(record, "StudentId", "student_id") or ""
            ok, msg = user_service.register_user(
                sid,
                self._pick(record, "Name", "name") or "",
                self._pick(record, "Password", "password") or "",
                self._pick(record, "tel", "Tel", "contact"),
            )
            if not ok:
                errors.append(f"row {index}: {msg}")
                continue
            imported += 1
            flag = str(self._pick(record, "IsAdmin", "is_admin") or "0").strip().lower()
            if flag in ("1", "true", "yes", "y"):
                user_service.set_admin_flag(sid, True)
        return self._summary("User import", imported, errors)

    @staticmethod
    def _summary(title, imported, errors):
        message = f"{title} finished: {imported} record(s) imported, {len(errors)} skipped."
        if errors:
            message += " First issues: " + "; ".join(errors[:5])
        log_operation("IMPORT", current_operator(), message)
        return imported > 0, message, imported


data_io = DataIO()
