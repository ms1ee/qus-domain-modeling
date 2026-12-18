"""Import and export of user and book data in JSON and CSV formats."""

import csv
import json
import os
import re
from datetime import datetime

from config.settings import FILE_PATHS
from services.book_service import book_service
from services.user_service import user_service
from utils.database import DatabaseError, db_manager
from utils.logger import log_error, log_operation

USER_EXPORT_FIELDS = ["StudentId", "Name", "IsAdmin", "tel", "CreateTime", "UpdateTime"]
BOOK_EXPORT_FIELDS = [
    "BookName", "BookId", "Auth", "Category", "Publisher", "PublishTime",
    "NumStorage", "NumCanBorrow", "NumBookinged",
]

# Normalised header names -> canonical names used by the import logic.
FIELD_ALIASES = {
    "title": "bookname",
    "author": "auth",
    "stock": "numstorage",
    "stockquantity": "numstorage",
    "publicationtime": "publishtime",
    "publicationdate": "publishtime",
    "contact": "tel",
    "phone": "tel",
    "email": "tel",
    "isbn": "bookid",
    "name": "name",
}


def _default_path(prefix, extension):
    os.makedirs(FILE_PATHS["export_dir"], exist_ok=True)
    stamp = datetime.now().strftime("%Y%m%d_%H%M%S")
    return os.path.join(FILE_PATHS["export_dir"], f"{prefix}_{stamp}.{extension}")


def _normalise_key(key):
    cleaned = re.sub(r"[^a-z0-9]", "", str(key).lower())
    return FIELD_ALIASES.get(cleaned, cleaned)


class DataService:
    # ------------------------------------------------------------------
    # Export
    # ------------------------------------------------------------------
    def export_users_csv(self, path=None):
        """Export user data (without password hashes) to CSV. Returns the file path or None."""
        try:
            rows = db_manager.execute_query(
                "SELECT StudentId, Name, IsAdmin, tel, CreateTime, UpdateTime FROM user ORDER BY StudentId"
            )
        except DatabaseError:
            return None
        target = path or _default_path("users_export", "csv")
        try:
            with open(target, "w", newline="", encoding="utf-8-sig") as handle:
                writer = csv.DictWriter(handle, fieldnames=USER_EXPORT_FIELDS)
                writer.writeheader()
                writer.writerows(rows)
        except OSError as exc:
            log_error("export_users", f"{target}: {exc}")
            return None
        log_operation("EXPORT", "admin", f"users exported to {target} ({len(rows)} records)")
        return target

    def export_books_json(self, path=None):
        """Export book data to JSON. Returns the file path or None."""
        try:
            rows = db_manager.execute_query("SELECT * FROM book ORDER BY BookId")
        except DatabaseError:
            return None
        data = [{field: row.get(field) for field in BOOK_EXPORT_FIELDS} for row in rows]
        target = path or _default_path("books_export", "json")
        try:
            with open(target, "w", encoding="utf-8") as handle:
                json.dump(data, handle, ensure_ascii=False, indent=2)
        except OSError as exc:
            log_error("export_books", f"{target}: {exc}")
            return None
        log_operation("EXPORT", "admin", f"books exported to {target} ({len(data)} records)")
        return target

    # ------------------------------------------------------------------
    # Import
    # ------------------------------------------------------------------
    @staticmethod
    def _load_records(file_path):
        """Read JSON or CSV records. Returns (records, error_message)."""
        if not file_path or not os.path.isfile(file_path):
            return None, f"File not found: {file_path}"
        extension = os.path.splitext(file_path)[1].lower()
        try:
            with open(file_path, "r", encoding="utf-8-sig", newline="") as handle:
                if extension == ".json":
                    data = json.load(handle)
                    if isinstance(data, dict):
                        data = next((value for value in data.values() if isinstance(value, list)), None)
                    if not isinstance(data, list):
                        return None, "The JSON file must contain a list of records."
                    records = data
                elif extension == ".csv":
                    records = list(csv.DictReader(handle))
                else:
                    return None, "Unsupported file type. Please use a .json or .csv file."
        except FileNotFoundError:
            return None, "File not found."
        except PermissionError:
            return None, "Permission denied while reading the file."
        except json.JSONDecodeError as exc:
            return None, f"Invalid JSON format (line {exc.lineno})."
        except (UnicodeDecodeError, csv.Error) as exc:
            return None, f"The file could not be parsed: {exc}"
        except OSError as exc:
            return None, f"File operation failed: {exc.strerror or exc}"
        return [record for record in records if isinstance(record, dict)], ""

    @staticmethod
    def _normalise_record(raw):
        record = {}
        for key, value in raw.items():
            if key is None:
                continue
            if value is None or (isinstance(value, str) and not value.strip()):
                value = None
            elif isinstance(value, str):
                value = value.strip()
            record[_normalise_key(key)] = value
        return record

    def import_file(self, file_path, data_type):
        """Import users ('users') or books ('books') from a JSON or CSV file.

        Returns (success, summary_message). Duplicates and invalid rows are skipped and reported.
        """
        if data_type not in ("users", "books"):
            return False, "Unknown import type."
        records, error = self._load_records(file_path)
        if records is None:
            return False, error
        if not records:
            return False, "The file contains no records."
        imported, skipped, problems = 0, 0, []
        for index, raw in enumerate(records, start=1):
            record = self._normalise_record(raw)
            if data_type == "users":
                ok, message = user_service.register_user(
                    record.get("studentid"),
                    record.get("name"),
                    record.get("password"),
                    record.get("tel"),
                )
            else:
                stock = record.get("numstorage")
                ok, message = book_service.add_book(
                    book_name=record.get("bookname"),
                    book_id=record.get("bookid"),
                    auth=record.get("auth"),
                    category=record.get("category"),
                    publisher=record.get("publisher"),
                    publish_time=record.get("publishtime"),
                    num_storage=stock if stock is not None else 0,
                )
            if ok:
                imported += 1
            else:
                skipped += 1
                if len(problems) < 10:
                    problems.append(f"Record {index}: {message}")
        summary = f"Import finished: {imported} imported, {skipped} skipped out of {len(records)} record(s)."
        if problems:
            summary += "\nDetails (first problems):\n  " + "\n  ".join(problems)
        log_operation("IMPORT", "admin", f"{data_type} from {file_path}: {imported} ok, {skipped} skipped")
        return True, summary


data_service = DataService()
