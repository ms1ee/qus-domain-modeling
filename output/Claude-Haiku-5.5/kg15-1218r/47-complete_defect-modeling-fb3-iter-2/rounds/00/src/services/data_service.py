"""Data import and export: users to CSV, books to JSON, and JSON/CSV import of users and books."""
import csv
import json
import os
from datetime import datetime

from config.settings import FILE_PATHS
from services.book_service import book_service
from services.user_service import user_service
from utils.logger import log_error, log_operation

USER_EXPORT_FIELDS = ["StudentId", "Name", "IsAdmin", "tel", "CreateTime", "UpdateTime"]


def _stamp():
    return datetime.now().strftime("%Y%m%d_%H%M%S")


def _norm_key(key):
    return str(key).lower().replace("_", "").replace(" ", "")


def _text(value):
    return "" if value is None else str(value).strip()


def _first(record, keys):
    for key in keys:
        if key in record and record[key] is not None and _text(record[key]) != "":
            return record[key]
    return None


class DataService:
    """Exports and imports business data. Methods return None/False on file errors."""

    def export_users_csv(self, file_path=None):
        path = file_path or os.path.join(FILE_PATHS["export_dir"], f"users_{_stamp()}.csv")
        users = user_service.get_all_users()  # password hashes are intentionally excluded
        try:
            directory = os.path.dirname(path)
            if directory:
                os.makedirs(directory, exist_ok=True)
            with open(path, "w", newline="", encoding="utf-8") as fh:
                writer = csv.DictWriter(fh, fieldnames=USER_EXPORT_FIELDS, extrasaction="ignore")
                writer.writeheader()
                writer.writerows(users)
        except (OSError, csv.Error) as exc:
            log_error("EXPORT_USERS", str(exc))
            return None
        log_operation("EXPORT", "admin", f"users exported to {path}")
        return path

    def export_books_json(self, file_path=None):
        path = file_path or os.path.join(FILE_PATHS["export_dir"], f"books_{_stamp()}.json")
        books = book_service.get_all_books()
        try:
            directory = os.path.dirname(path)
            if directory:
                os.makedirs(directory, exist_ok=True)
            with open(path, "w", encoding="utf-8") as fh:
                json.dump(books, fh, indent=2, ensure_ascii=False, default=str)
        except (OSError, TypeError, ValueError) as exc:
            log_error("EXPORT_BOOKS", str(exc))
            return None
        log_operation("EXPORT", "admin", f"books exported to {path}")
        return path

    def _load_records(self, file_path):
        ext = os.path.splitext(file_path)[1].lower()
        if ext == ".json":
            with open(file_path, encoding="utf-8") as fh:
                data = json.load(fh)
            if isinstance(data, list):
                records = data
            elif isinstance(data, dict):
                records = []
                for value in data.values():
                    if isinstance(value, list):
                        records.extend(value)
            else:
                raise ValueError("JSON root must be a list or an object")
        elif ext == ".csv":
            with open(file_path, newline="", encoding="utf-8-sig") as fh:
                records = list(csv.DictReader(fh))
        else:
            raise ValueError("Unsupported file type. Use a .json or .csv file.")
        return records

    def import_file(self, file_path):
        """Import users and/or books from a JSON or CSV file. Returns (bool, message)."""
        if not file_path or not str(file_path).strip():
            return False, "No file path was given."
        path = str(file_path).strip().strip('"')
        try:
            records = self._load_records(path)
        except FileNotFoundError:
            return False, f"File not found: {path}"
        except PermissionError:
            return False, f"Permission denied when reading: {path}"
        except (ValueError, UnicodeDecodeError, csv.Error) as exc:
            log_error("IMPORT", f"{path}: {exc}")
            return False, f"Invalid file format: {exc}"
        except OSError as exc:
            log_error("IMPORT", f"{path}: {exc}")
            return False, f"Could not read the file: {exc}"

        books_ok = books_skip = users_ok = users_skip = 0
        errors = []
        for index, raw in enumerate(records, start=1):
            if not isinstance(raw, dict):
                books_skip += 1
                errors.append(f"record {index}: not an object")
                continue
            rec = {_norm_key(k): v for k, v in raw.items() if k is not None}
            if "bookid" in rec:
                ok, msg = self._import_book(rec)
                if ok:
                    books_ok += 1
                else:
                    books_skip += 1
                    errors.append(f"record {index}: {msg}")
            elif "studentid" in rec:
                ok, msg = self._import_user(rec)
                if ok:
                    users_ok += 1
                else:
                    users_skip += 1
                    errors.append(f"record {index}: {msg}")
            else:
                books_skip += 1
                errors.append(f"record {index}: unrecognised record type")

        log_operation("IMPORT", "admin", f"{path}: books {books_ok} ok/{books_skip} skipped, "
                                          f"users {users_ok} ok/{users_skip} skipped")
        summary = (f"Import finished: {books_ok} book(s) added, {books_skip} skipped; "
                   f"{users_ok} user(s) added, {users_skip} skipped.")
        if errors:
            summary += "\n  First problems: " + "; ".join(errors[:5])
        return True, summary

    def _import_book(self, rec):
        stock = _first(rec, ["numstorage", "stock", "quantity"])
        return book_service.add_book(
            book_name=_text(_first(rec, ["bookname", "title"])),
            book_id=_text(rec.get("bookid")),
            auth=_text(_first(rec, ["auth", "author"])),
            category=_text(rec.get("category")) or None,
            publisher=_text(rec.get("publisher")) or None,
            publish_time=_text(_first(rec, ["publishtime", "publishdate"])) or None,
            num_storage=_text(stock) or "0",
        )

    def _import_user(self, rec):
        is_admin_raw = _text(rec.get("isadmin")).lower()
        ok, msg = user_service.register_user(
            student_id=_text(rec.get("studentid")),
            name=_text(rec.get("name")),
            password=_text(rec.get("password")),
            tel=_text(rec.get("tel") or rec.get("contact")) or None,
        )
        if ok and is_admin_raw in ("1", "true", "yes", "y", "admin"):
            user_service.set_role(_text(rec.get("studentid")), True)
        return ok, msg


data_service = DataService()
