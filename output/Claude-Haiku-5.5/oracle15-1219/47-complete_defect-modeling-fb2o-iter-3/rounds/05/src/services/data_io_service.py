"""Import and export of user and book data in JSON and CSV formats."""
import csv
import json
import os
from datetime import datetime

from config.settings import FILE_PATHS, ensure_directories
from services.auth_service import auth_service
from services.book_service import book_service
from services.user_service import user_service
from utils.database import db_manager
from utils.logger import log_error, log_operation


class DataIOService:
    USER_EXPORT_COLUMNS = ["StudentId", "Name", "IsAdmin", "tel", "CreateTime", "UpdateTime"]

    def _default_path(self, name, extension):
        ensure_directories()
        stamp = datetime.now().strftime("%Y%m%d_%H%M%S")
        return os.path.join(FILE_PATHS["export_dir"], f"{name}_{stamp}.{extension}")

    @staticmethod
    def _norm(key):
        return str(key).strip().lower().replace("_", "").replace(" ", "").replace("-", "")

    @staticmethod
    def _get(record, *names):
        for name in names:
            value = record.get(name)
            if value is not None and str(value).strip() != "":
                return str(value).strip()
        return None

    def _load_records(self, path):
        """Parse a JSON or CSV file into a list of dicts with normalised keys."""
        extension = os.path.splitext(path)[1].lower()
        with open(path, "r", encoding="utf-8-sig", newline="") as handle:
            if extension == ".json":
                data = json.load(handle)
                if isinstance(data, dict):
                    list_values = [value for value in data.values() if isinstance(value, list)]
                    data = list_values[0] if list_values else [data]
                if not isinstance(data, list):
                    raise ValueError("JSON file must contain a list of records.")
            elif extension == ".csv":
                data = list(csv.DictReader(handle))
            else:
                raise ValueError("Unsupported file type. Use a .json or .csv file.")
        records = []
        for item in data:
            if isinstance(item, dict):
                records.append({self._norm(k): v for k, v in item.items() if k is not None})
        return records

    def export_users_csv(self, path=None):
        """Export users to CSV (password hashes are never exported). Returns the path or None."""
        try:
            rows = db_manager.execute_query(
                "SELECT StudentId, Name, IsAdmin, tel, CreateTime, UpdateTime FROM user ORDER BY StudentId"
            )
            target = path or self._default_path("users", "csv")
            os.makedirs(os.path.dirname(os.path.abspath(target)), exist_ok=True)
            with open(target, "w", newline="", encoding="utf-8-sig") as handle:
                writer = csv.DictWriter(handle, fieldnames=self.USER_EXPORT_COLUMNS, extrasaction="ignore")
                writer.writeheader()
                for row in rows:
                    writer.writerow(row)
            log_operation("export_users", auth_service.actor_id(), f"file={target}")
            return target
        except (OSError, csv.Error) as exc:
            log_error("export_users", str(exc))
            return None

    def export_books_json(self, path=None):
        """Export books to JSON. Returns the path or None."""
        try:
            rows = db_manager.execute_query("SELECT * FROM book ORDER BY BookId")
            target = path or self._default_path("books", "json")
            os.makedirs(os.path.dirname(os.path.abspath(target)), exist_ok=True)
            with open(target, "w", encoding="utf-8") as handle:
                json.dump(rows, handle, ensure_ascii=False, indent=2, default=str)
            log_operation("export_books", auth_service.actor_id(), f"file={target}")
            return target
        except (OSError, TypeError, ValueError) as exc:
            log_error("export_books", str(exc))
            return None

    def import_books(self, file_path):
        """Import books from a JSON or CSV file. Returns (success, message)."""
        try:
            records = self._load_records(file_path)
        except FileNotFoundError:
            return False, f"File not found: {file_path}"
        except PermissionError:
            return False, f"Permission denied while reading: {file_path}"
        except (json.JSONDecodeError, UnicodeDecodeError, csv.Error, ValueError) as exc:
            log_error("import_books", str(exc))
            return False, f"Could not parse the file: {exc}"
        except OSError as exc:
            log_error("import_books", str(exc))
            return False, f"File error: {exc}"

        imported = 0
        errors = []
        for index, record in enumerate(records, start=1):
            success, message = book_service.add_book(
                self._get(record, "bookname", "title") or "",
                self._get(record, "bookid", "isbn", "id") or "",
                self._get(record, "auth", "author") or "",
                self._get(record, "category"),
                self._get(record, "publisher"),
                self._get(record, "publishtime", "publishdate"),
                self._get(record, "numstorage", "stock", "quantity") or "0",
            )
            if success:
                imported += 1
            else:
                errors.append(f"record {index}: {message}")
        summary = f"Imported {imported} of {len(records)} book record(s)."
        if errors:
            summary += " Skipped: " + "; ".join(errors[:5])
            if len(errors) > 5:
                summary += f" (and {len(errors) - 5} more)"
        log_operation("import_books", auth_service.actor_id(), f"file={file_path} imported={imported}")
        return imported > 0 or not records, summary

    def import_users(self, file_path):
        """Import users from a JSON or CSV file (plain-text passwords are hashed on import)."""
        try:
            records = self._load_records(file_path)
        except FileNotFoundError:
            return False, f"File not found: {file_path}"
        except PermissionError:
            return False, f"Permission denied while reading: {file_path}"
        except (json.JSONDecodeError, UnicodeDecodeError, csv.Error, ValueError) as exc:
            log_error("import_users", str(exc))
            return False, f"Could not parse the file: {exc}"
        except OSError as exc:
            log_error("import_users", str(exc))
            return False, f"File error: {exc}"

        imported = 0
        errors = []
        for index, record in enumerate(records, start=1):
            success, message = user_service.register_user(
                self._get(record, "studentid", "id") or "",
                self._get(record, "name") or "",
                self._get(record, "password") or "",
                self._get(record, "tel", "contact"),
            )
            if success:
                imported += 1
            else:
                errors.append(f"record {index}: {message}")
        summary = f"Imported {imported} of {len(records)} user record(s)."
        if errors:
            summary += " Skipped: " + "; ".join(errors[:5])
            if len(errors) > 5:
                summary += f" (and {len(errors) - 5} more)"
        log_operation("import_users", auth_service.actor_id(), f"file={file_path} imported={imported}")
        return imported > 0 or not records, summary


data_io_service = DataIOService()
