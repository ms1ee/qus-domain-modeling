"""Data import and export (JSON and CSV)."""
import csv
import json
import os
import re
from dataclasses import asdict
from datetime import datetime

from config.settings import FILE_PATHS
from services.book_service import book_service
from services.user_service import user_service
from utils.logger import log_error, log_operation
from utils.validators import clean


class DataService:
    USER_EXPORT_FIELDS = ("student_id", "name", "is_admin", "tel", "create_time")

    def _default_path(self, name, extension):
        stamp = datetime.now().strftime("%Y%m%d_%H%M%S")
        return os.path.join(FILE_PATHS["export_dir"], f"{name}_{stamp}.{extension}")

    def export_users_csv(self, file_path=None):
        """Export user data (without password hashes) as CSV. Returns the path or None."""
        path = file_path or self._default_path("users", "csv")
        users = user_service.get_all_users()
        try:
            os.makedirs(os.path.dirname(path) or ".", exist_ok=True)
            with open(path, "w", newline="", encoding="utf-8") as handle:
                writer = csv.DictWriter(handle, fieldnames=self.USER_EXPORT_FIELDS)
                writer.writeheader()
                for user in users:
                    writer.writerow({
                        "student_id": user.student_id,
                        "name": user.name,
                        "is_admin": int(user.is_admin),
                        "tel": user.tel or "",
                        "create_time": user.create_time or "",
                    })
        except OSError as exc:
            log_error("export_users_csv", str(exc))
            return None
        log_operation("EXPORT_USERS", None, f"{len(users)} users -> {path}")
        return path

    def export_books_json(self, file_path=None):
        """Export book data as JSON. Returns the path or None."""
        path = file_path or self._default_path("books", "json")
        books = book_service.get_all_books()
        try:
            os.makedirs(os.path.dirname(path) or ".", exist_ok=True)
            with open(path, "w", encoding="utf-8") as handle:
                json.dump([asdict(book) for book in books], handle, ensure_ascii=False, indent=2)
        except OSError as exc:
            log_error("export_books_json", str(exc))
            return None
        log_operation("EXPORT_BOOKS", None, f"{len(books)} books -> {path}")
        return path

    def import_users(self, file_path):
        """Import users from a JSON or CSV file. Returns (success, message)."""
        records, error = self._read_records(file_path)
        if records is None:
            return False, error
        created, failures = 0, []
        for index, raw in enumerate(records, start=1):
            row = self._normalize(raw)
            ok, message = user_service.register_user(
                row.get("studentid", ""), row.get("name", ""), row.get("password", ""), row.get("tel") or None
            )
            if not ok:
                failures.append(f"Row {index}: {message}")
                continue
            created += 1
            if self._truthy(row.get("isadmin")):
                user_service.set_user_role(row.get("studentid", ""), True)
        log_operation("IMPORT_USERS", None, f"created={created} failed={len(failures)}")
        return self._summary("user", created, failures)

    def import_books(self, file_path):
        """Import books from a JSON or CSV file. Returns (success, message)."""
        records, error = self._read_records(file_path)
        if records is None:
            return False, error
        created, failures = 0, []
        for index, raw in enumerate(records, start=1):
            row = self._normalize(raw)
            stock_text = row.get("numstorage", "") or "0"
            try:
                stock = int(float(stock_text))
            except ValueError:
                failures.append(f"Row {index}: invalid stock quantity '{stock_text}'")
                continue
            ok, message = book_service.add_book(
                row.get("bookname", ""),
                row.get("bookid", ""),
                row.get("auth") or row.get("author", ""),
                row.get("category") or None,
                row.get("publisher") or None,
                row.get("publishtime") or None,
                stock,
            )
            if ok:
                created += 1
            else:
                failures.append(f"Row {index}: {message}")
        log_operation("IMPORT_BOOKS", None, f"created={created} failed={len(failures)}")
        return self._summary("book", created, failures)

    @staticmethod
    def _summary(kind, created, failures):
        message = f"Imported {created} {kind}(s)."
        if failures:
            message += f" {len(failures)} row(s) failed: " + "; ".join(failures[:5])
            if len(failures) > 5:
                message += " ..."
        return created > 0 or not failures, message

    @staticmethod
    def _normalize(raw):
        result = {}
        for key, value in raw.items():
            if key is None:
                continue
            norm_key = re.sub(r"[^a-z]", "", str(key).lower())
            result[norm_key] = "" if value is None else clean(value)
        return result

    @staticmethod
    def _truthy(value):
        return clean(value).lower() in ("1", "true", "yes", "y", "admin")

    @staticmethod
    def _read_records(file_path):
        """Read a JSON or CSV file. Returns (records, error_message)."""
        path = clean(file_path)
        if not path:
            return None, "File path cannot be empty."
        extension = os.path.splitext(path)[1].lower()
        try:
            if extension == ".json":
                with open(path, encoding="utf-8") as handle:
                    data = json.load(handle)
                if isinstance(data, dict):
                    for key in ("users", "books", "data", "records"):
                        if isinstance(data.get(key), list):
                            data = data[key]
                            break
                if not isinstance(data, list):
                    return None, "The JSON file must contain a list of records."
                records = data
            elif extension == ".csv":
                with open(path, newline="", encoding="utf-8-sig") as handle:
                    records = list(csv.DictReader(handle))
            else:
                return None, "Unsupported file type. Please use a .json or .csv file."
        except FileNotFoundError:
            return None, f"File not found: {path}"
        except PermissionError:
            return None, f"Permission denied when reading: {path}"
        except (json.JSONDecodeError, UnicodeDecodeError, csv.Error) as exc:
            log_error("read_records", str(exc))
            return None, f"Could not parse the file: {exc}"
        except OSError as exc:
            log_error("read_records", str(exc))
            return None, f"File error: {exc}"
        if not all(isinstance(item, dict) for item in records):
            return None, "Every record must be an object with named fields."
        return records, ""


data_service = DataService()
