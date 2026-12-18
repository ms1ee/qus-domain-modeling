"""Import and export of user and book data (CSV and JSON)."""

import csv
import json
import os
import re
from datetime import datetime

from config.settings import FILE_PATHS
from services.book_service import book_service
from services.user_service import user_service
from utils.logger import log_error, log_operation

USER_EXPORT_FIELDS = ["StudentId", "Name", "IsAdmin", "tel", "CreateTime", "UpdateTime"]
BOOK_EXPORT_FIELDS = [
    "BookName", "BookId", "Auth", "Category", "Publisher", "PublishTime",
    "NumStorage", "NumCanBorrow", "NumBookinged",
]


def _stamp():
    return datetime.now().strftime("%Y%m%d_%H%M%S")


def _normalize_key(key):
    return re.sub(r"[\s_\-]", "", str(key)).lower()


class DataService:
    """Exports users (CSV) and books (JSON); imports JSON or CSV files."""

    def export_users_csv(self, path=None):
        """Export user data (without password hashes) to CSV. Returns the path or None."""
        target = path or os.path.join(FILE_PATHS["export_dir"], f"users_{_stamp()}.csv")
        try:
            users = user_service.get_all_users()
            os.makedirs(os.path.dirname(os.path.abspath(target)), exist_ok=True)
            with open(target, "w", newline="", encoding="utf-8-sig") as handle:
                writer = csv.DictWriter(handle, fieldnames=USER_EXPORT_FIELDS, extrasaction="ignore")
                writer.writeheader()
                for user in users:
                    writer.writerow({field: user.get(field) for field in USER_EXPORT_FIELDS})
        except (OSError, csv.Error) as exc:
            log_error("export_users_csv", str(exc))
            return None
        log_operation("export", "admin", f"users exported to {target}")
        return target

    def export_books_json(self, path=None):
        """Export book data to JSON. Returns the path or None."""
        target = path or os.path.join(FILE_PATHS["export_dir"], f"books_{_stamp()}.json")
        try:
            books = book_service.get_all_books()
            data = [{field: book.get(field) for field in BOOK_EXPORT_FIELDS} for book in books]
            os.makedirs(os.path.dirname(os.path.abspath(target)), exist_ok=True)
            with open(target, "w", encoding="utf-8") as handle:
                json.dump(data, handle, ensure_ascii=False, indent=2)
        except (OSError, TypeError, ValueError) as exc:
            log_error("export_books_json", str(exc))
            return None
        log_operation("export", "admin", f"books exported to {target}")
        return target

    def _load_records(self, path, ext):
        if ext == ".json":
            with open(path, "r", encoding="utf-8-sig") as handle:
                data = json.load(handle)
            if isinstance(data, dict):
                collected = []
                for value in data.values():
                    if isinstance(value, list):
                        collected.extend(value)
                data = collected
            if not isinstance(data, list):
                raise ValueError("JSON content must be a list of records.")
            raw_records = data
        elif ext == ".csv":
            with open(path, "r", newline="", encoding="utf-8-sig") as handle:
                raw_records = list(csv.DictReader(handle))
        else:
            return None
        records = []
        for item in raw_records:
            if isinstance(item, dict):
                records.append({
                    _normalize_key(key): (value.strip() if isinstance(value, str) else value)
                    for key, value in item.items() if key is not None
                })
        return records

    def _import_book(self, record):
        stock = record.get("numstorage", record.get("stock", 0))
        if stock in (None, ""):
            stock = 0
        return book_service.add_book(
            record.get("bookname", ""),
            record.get("bookid"),
            record.get("auth", record.get("author", "")),
            record.get("category") or None,
            record.get("publisher") or None,
            record.get("publishtime") or None,
            stock,
        )

    def _import_user(self, record):
        ok, msg = user_service.register_user(
            record.get("studentid"),
            record.get("name"),
            record.get("password"),
            record.get("tel") or None,
        )
        if ok and str(record.get("isadmin", "0")).strip().lower() in ("1", "true", "yes"):
            user_service.set_permission(record.get("studentid"), True)
        return ok, msg

    def import_file(self, path):
        """Import books or users from a JSON or CSV file. Returns (bool, message)."""
        path = str(path or "").strip().strip('"').strip("'")
        if not path:
            return False, "No file path provided."
        if not os.path.isfile(path):
            return False, "File not found."
        ext = os.path.splitext(path)[1].lower()
        try:
            records = self._load_records(path, ext)
        except FileNotFoundError:
            return False, "File not found."
        except PermissionError:
            return False, "Permission denied while reading the file."
        except (OSError, ValueError, csv.Error) as exc:
            log_error("import_file", str(exc))
            return False, "The file could not be parsed. Check the file format."
        if records is None:
            return False, "Unsupported file type. Use a .json or .csv file."
        if not records:
            return False, "No records were found in the file."

        imported = skipped = 0
        reasons = []
        for record in records:
            if "bookid" in record:
                ok, msg = self._import_book(record)
            elif "studentid" in record:
                ok, msg = self._import_user(record)
            else:
                ok, msg = False, "record has neither BookId nor StudentId"
            if ok:
                imported += 1
            else:
                skipped += 1
                if len(reasons) < 5:
                    reasons.append(msg)
        summary = f"Import finished: {imported} record(s) imported, {skipped} skipped."
        if reasons:
            summary += " Reasons: " + "; ".join(reasons)
        log_operation("import", "admin", f"{path}: imported={imported}, skipped={skipped}")
        return True, summary


data_service = DataService()
