"""Batch import and export of users and books in JSON and CSV formats."""
import csv
import json
import os
from datetime import datetime

from config.settings import FILE_PATHS
from services.book_service import book_service
from services.user_service import user_service
from utils.logger import log_error, log_operation

BOOK_FIELDS = {
    "BookName": ("BookName", "book_name", "title", "name"),
    "BookId": ("BookId", "book_id", "id", "isbn"),
    "Auth": ("Auth", "author", "auth"),
    "Category": ("Category", "category"),
    "Publisher": ("Publisher", "publisher"),
    "PublishTime": ("PublishTime", "publish_time", "publication_time"),
    "NumStorage": ("NumStorage", "stock", "num_storage", "quantity"),
}

USER_FIELDS = {
    "StudentId": ("StudentId", "student_id", "id"),
    "Name": ("Name", "name"),
    "Password": ("Password", "password"),
    "tel": ("tel", "contact", "phone"),
    "IsAdmin": ("IsAdmin", "is_admin", "admin"),
}

USER_EXPORT_COLUMNS = ["StudentId", "Name", "IsAdmin", "tel", "CreateTime", "UpdateTime"]


def _stamp():
    return datetime.now().strftime("%Y%m%d_%H%M%S")


def _target_path(path, default_name):
    if path:
        return path
    return os.path.join(FILE_PATHS["export_dir"], f"{default_name}_{_stamp()}")


def _read_records(file_path):
    ext = os.path.splitext(file_path)[1].lower()
    with open(file_path, "r", encoding="utf-8-sig", newline="") as fh:
        if ext == ".json":
            data = json.load(fh)
            if isinstance(data, dict):
                data = next((value for value in data.values() if isinstance(value, list)), None)
            if not isinstance(data, list):
                raise ValueError("JSON file must contain a list of records.")
            return [item for item in data if isinstance(item, dict)]
        if ext == ".csv":
            return list(csv.DictReader(fh))
    raise ValueError("Unsupported file type. Use .json or .csv.")


def _pick(record, aliases):
    for key in aliases:
        if key in record and record[key] is not None:
            text = str(record[key]).strip()
            if text != "":
                return text
    return None


class ImportExportService:
    """Exports user/book data and imports records from JSON or CSV files."""

    def export_users_csv(self, path=None):
        """Write users (without passwords) to CSV. Returns the file path or None."""
        try:
            target = _target_path(path, "users") + ("" if path else ".csv")
            os.makedirs(os.path.dirname(os.path.abspath(target)), exist_ok=True)
            rows = user_service.get_all_users()
            with open(target, "w", newline="", encoding="utf-8") as fh:
                writer = csv.DictWriter(fh, fieldnames=USER_EXPORT_COLUMNS, extrasaction="ignore")
                writer.writeheader()
                writer.writerows(rows)
            log_operation("export_users", "admin", target)
            return target
        except (OSError, ValueError, csv.Error) as exc:
            log_error("export_users", str(exc))
            return None

    def export_books_json(self, path=None):
        """Write all books to a JSON file. Returns the file path or None."""
        try:
            target = _target_path(path, "books") + ("" if path else ".json")
            os.makedirs(os.path.dirname(os.path.abspath(target)), exist_ok=True)
            rows = book_service.get_all_books()
            with open(target, "w", encoding="utf-8") as fh:
                json.dump(rows, fh, ensure_ascii=False, indent=2, default=str)
            log_operation("export_books", "admin", target)
            return target
        except (OSError, ValueError, TypeError) as exc:
            log_error("export_books", str(exc))
            return None

    def import_books(self, file_path):
        """Import books from a JSON or CSV file. Returns (success, message)."""
        if not file_path or not str(file_path).strip():
            return False, "No file path was given."
        try:
            records = _read_records(str(file_path).strip())
        except FileNotFoundError:
            return False, "File not found. Check the path and try again."
        except PermissionError:
            return False, "Permission denied while reading the file."
        except UnicodeDecodeError:
            return False, "The file is not UTF-8 encoded."
        except (ValueError, csv.Error, OSError) as exc:
            log_error("import_books", str(exc))
            return False, f"Could not parse the file: {exc}"

        if not records:
            return False, "The file contains no records."

        imported, failed, errors = 0, 0, []
        for index, record in enumerate(records, start=1):
            fields = {key: _pick(record, aliases) for key, aliases in BOOK_FIELDS.items()}
            if not (fields["BookName"] and fields["BookId"] and fields["Auth"]):
                failed += 1
                errors.append(f"record {index}: missing title, book ID or author")
                continue
            ok, msg = book_service.add_book(
                fields["BookName"], fields["BookId"], fields["Auth"],
                fields["Category"], fields["Publisher"], fields["PublishTime"],
                fields["NumStorage"] or "0",
            )
            if ok:
                imported += 1
            else:
                failed += 1
                errors.append(f"record {index}: {msg}")

        log_operation("import_books", "admin", f"imported={imported} failed={failed}")
        summary = f"Imported {imported} book(s); {failed} failed."
        if errors:
            summary += " Details: " + " | ".join(errors[:5])
        return imported > 0, summary

    def import_users(self, file_path):
        """Import users from a JSON or CSV file. Returns (success, message)."""
        if not file_path or not str(file_path).strip():
            return False, "No file path was given."
        try:
            records = _read_records(str(file_path).strip())
        except FileNotFoundError:
            return False, "File not found. Check the path and try again."
        except PermissionError:
            return False, "Permission denied while reading the file."
        except UnicodeDecodeError:
            return False, "The file is not UTF-8 encoded."
        except (ValueError, csv.Error, OSError) as exc:
            log_error("import_users", str(exc))
            return False, f"Could not parse the file: {exc}"

        if not records:
            return False, "The file contains no records."

        imported, failed, errors = 0, 0, []
        for index, record in enumerate(records, start=1):
            fields = {key: _pick(record, aliases) for key, aliases in USER_FIELDS.items()}
            if not (fields["StudentId"] and fields["Name"] and fields["Password"]):
                failed += 1
                errors.append(f"record {index}: missing student ID, name or password")
                continue
            ok, msg = user_service.register_user(
                fields["StudentId"], fields["Name"], fields["Password"], fields["tel"]
            )
            if ok:
                imported += 1
                if (fields["IsAdmin"] or "").lower() in ("1", "true", "yes", "y", "admin"):
                    user_service.set_user_role(fields["StudentId"], True)
            else:
                failed += 1
                errors.append(f"record {index}: {msg}")

        log_operation("import_users", "admin", f"imported={imported} failed={failed}")
        summary = f"Imported {imported} user(s); {failed} failed."
        if errors:
            summary += " Details: " + " | ".join(errors[:5])
        return imported > 0, summary


import_export_service = ImportExportService()
