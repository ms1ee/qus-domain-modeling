"""Import and export of user and book data in JSON and CSV formats."""
import csv
import datetime
import json
import os

from config.settings import FILE_PATHS
from services.book_service import book_service
from services.auth_service import auth_service
from services.user_service import user_service
from utils.database import DatabaseError, db_manager
from utils.logger import log_error, log_operation

USER_EXPORT_FIELDS = ["StudentId", "Name", "IsAdmin", "tel", "CreateTime"]
BOOK_EXPORT_FIELDS = ["BookName", "BookId", "Auth", "Category", "Publisher", "PublishTime",
                      "NumStorage", "NumCanBorrow", "NumBookinged"]


class ImportExportService:
    """Exports users to CSV and books to JSON; imports users and books from JSON or CSV."""

    def _default_path(self, name, extension) -> str:
        stamp = datetime.datetime.now().strftime("%Y%m%d_%H%M%S")
        return os.path.join(FILE_PATHS["export_dir"], f"{name}_{stamp}.{extension}")

    def export_users_csv(self, path=None):
        """Export user data (without password hashes) as CSV. Returns the path or None."""
        path = path or self._default_path("users", "csv")
        try:
            rows = db_manager.execute_query(
                "SELECT StudentId, Name, IsAdmin, tel, CreateTime FROM user ORDER BY StudentId"
            )
            os.makedirs(os.path.dirname(os.path.abspath(path)), exist_ok=True)
            with open(path, "w", newline="", encoding="utf-8") as handle:
                writer = csv.DictWriter(handle, fieldnames=USER_EXPORT_FIELDS)
                writer.writeheader()
                writer.writerows(rows)
        except (OSError, DatabaseError) as exc:
            log_error("export_users_csv", str(exc))
            return None
        log_operation("export", auth_service.actor_id(), f"Exported {len(rows)} users to {path}")
        return path

    def export_books_json(self, path=None):
        """Export book data as JSON. Returns the path or None."""
        path = path or self._default_path("books", "json")
        try:
            rows = db_manager.execute_query(
                "SELECT BookName, BookId, Auth, Category, Publisher, PublishTime, NumStorage, "
                "NumCanBorrow, NumBookinged FROM book ORDER BY BookId"
            )
            os.makedirs(os.path.dirname(os.path.abspath(path)), exist_ok=True)
            with open(path, "w", encoding="utf-8") as handle:
                json.dump({"books": rows}, handle, ensure_ascii=False, indent=2)
        except (OSError, DatabaseError) as exc:
            log_error("export_books_json", str(exc))
            return None
        log_operation("export", auth_service.actor_id(), f"Exported {len(rows)} books to {path}")
        return path

    def _read_records(self, path):
        """Read records from a JSON or CSV file. Returns (list of dicts or None, error message)."""
        if not path or not os.path.isfile(path):
            return None, f"File not found: {path}"
        extension = os.path.splitext(path)[1].lower()
        try:
            if extension == ".json":
                with open(path, encoding="utf-8") as handle:
                    data = json.load(handle)
                if isinstance(data, dict):
                    data = next((value for value in data.values() if isinstance(value, list)), None)
                if not isinstance(data, list):
                    return None, "JSON file must contain a list of records."
                return [dict(item) for item in data if isinstance(item, dict)], ""
            if extension == ".csv":
                with open(path, newline="", encoding="utf-8-sig") as handle:
                    return [dict(row) for row in csv.DictReader(handle)], ""
            return None, "Unsupported file format. Use a .json or .csv file."
        except FileNotFoundError:
            return None, f"File not found: {path}"
        except PermissionError:
            return None, f"Permission denied when reading: {path}"
        except json.JSONDecodeError as exc:
            return None, f"Invalid JSON format: {exc}"
        except (UnicodeDecodeError, csv.Error, OSError) as exc:
            return None, f"Unable to read file: {exc}"

    @staticmethod
    def _field(record, *keys) -> str:
        for key in keys:
            value = record.get(key)
            if value is not None:
                return str(value).strip()
        return ""

    def import_books(self, path):
        """Import books from JSON/CSV. Returns (bool success, str message)."""
        records, error = self._read_records(path)
        if records is None:
            return False, error
        added, problems = 0, []
        for index, record in enumerate(records, start=1):
            book_id = self._field(record, "BookId", "book_id")
            stock_text = self._field(record, "NumStorage", "stock", "num_storage") or "0"
            try:
                stock = int(stock_text)
            except ValueError:
                problems.append(f"Row {index} ({book_id or 'no ID'}): stock is not a whole number")
                continue
            ok, message = book_service.add_book(
                self._field(record, "BookName", "book_name", "title"),
                book_id,
                self._field(record, "Auth", "author"),
                self._field(record, "Category", "category") or None,
                self._field(record, "Publisher", "publisher") or None,
                self._field(record, "PublishTime", "publish_time") or None,
                stock,
            )
            if ok:
                added += 1
            else:
                problems.append(f"Row {index} ({book_id or 'no ID'}): {message}")
        summary = f"Imported {added} of {len(records)} book(s)."
        if problems:
            summary += " Skipped: " + "; ".join(problems[:5])
            if len(problems) > 5:
                summary += f" (and {len(problems) - 5} more)"
        log_operation("import", auth_service.actor_id(), f"Book import from {path}: {added} added")
        return added > 0 or not records, summary

    def import_users(self, path):
        """Import regular users from JSON/CSV. Passwords are hashed on import.
        Returns (bool success, str message)."""
        records, error = self._read_records(path)
        if records is None:
            return False, error
        added, problems = 0, []
        for index, record in enumerate(records, start=1):
            student_id = self._field(record, "StudentId", "student_id")
            ok, message = user_service.register_user(
                student_id,
                self._field(record, "Name", "name"),
                self._field(record, "Password", "password"),
                self._field(record, "tel", "Tel", "contact") or None,
            )
            if not ok:
                problems.append(f"Row {index} ({student_id or 'no ID'}): {message}")
                continue
            added += 1
            flag = self._field(record, "IsAdmin", "is_admin")
            if flag in ("1", "true", "True", "yes"):
                user_service.set_user_role(student_id, True)
        summary = f"Imported {added} of {len(records)} user(s)."
        if problems:
            summary += " Skipped: " + "; ".join(problems[:5])
            if len(problems) > 5:
                summary += f" (and {len(problems) - 5} more)"
        log_operation("import", auth_service.actor_id(), f"User import from {path}: {added} added")
        return added > 0 or not records, summary


import_export_service = ImportExportService()
