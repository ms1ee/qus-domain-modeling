"""Import and export of user and book data in JSON and CSV formats."""

import csv
import datetime
import json
import os

from config.settings import FILE_PATHS
from services.auth_service import auth_service
from services.book_service import book_service
from services.user_service import user_service
from utils.logger import log_error, log_operation

USER_EXPORT_FIELDS = ["StudentId", "Name", "IsAdmin", "tel", "CreateTime", "UpdateTime"]


def _operator():
    user = auth_service.current_user
    return user["StudentId"] if user else "system"


def _normalize_keys(record):
    return {str(key).strip().lower(): value for key, value in record.items()}


def _text(value):
    return "" if value is None else str(value).strip()


class DataIOService:
    @staticmethod
    def _export_path(prefix, extension):
        os.makedirs(FILE_PATHS["export_dir"], exist_ok=True)
        stamp = datetime.datetime.now().strftime("%Y%m%d_%H%M%S")
        return os.path.join(FILE_PATHS["export_dir"], f"{prefix}_{stamp}.{extension}")

    def export_users_csv(self, path=None):
        """Export user data (without passwords) as CSV. Returns (success, message)."""
        target = path or self._export_path("users", "csv")
        users = user_service.get_all_users()
        try:
            with open(target, "w", newline="", encoding="utf-8") as handle:
                writer = csv.DictWriter(handle, fieldnames=USER_EXPORT_FIELDS, extrasaction="ignore")
                writer.writeheader()
                writer.writerows(users)
        except PermissionError:
            log_error("export_users", f"permission denied: {target}")
            return False, "Permission denied while writing the export file."
        except OSError as exc:
            log_error("export_users", str(exc))
            return False, f"Export failed: {exc}"
        log_operation("export_users", _operator(), f"{len(users)} user(s) -> {target}")
        return True, f"Exported {len(users)} user(s) to {target}"

    def export_books_json(self, path=None):
        """Export book data as JSON. Returns (success, message)."""
        target = path or self._export_path("books", "json")
        books = book_service.get_all_books()
        try:
            with open(target, "w", encoding="utf-8") as handle:
                json.dump(books, handle, ensure_ascii=False, indent=2, default=str)
        except PermissionError:
            log_error("export_books", f"permission denied: {target}")
            return False, "Permission denied while writing the export file."
        except OSError as exc:
            log_error("export_books", str(exc))
            return False, f"Export failed: {exc}"
        log_operation("export_books", _operator(), f"{len(books)} book(s) -> {target}")
        return True, f"Exported {len(books)} book(s) to {target}"

    @staticmethod
    def _read_records(path):
        """Read records from a JSON (list of objects) or CSV file. Returns (records, error)."""
        if not path:
            return None, "No file path was given."
        extension = os.path.splitext(path)[1].lower()
        try:
            if extension == ".json":
                with open(path, encoding="utf-8") as handle:
                    data = json.load(handle)
                if not isinstance(data, list):
                    return None, "The JSON file must contain a list of records."
                return data, ""
            if extension == ".csv":
                with open(path, newline="", encoding="utf-8-sig") as handle:
                    return [dict(row) for row in csv.DictReader(handle)], ""
            return None, "Unsupported file format. Use a .json or .csv file."
        except FileNotFoundError:
            return None, f"File not found: {path}"
        except PermissionError:
            return None, "Permission denied while reading the file."
        except (ValueError, csv.Error, UnicodeDecodeError) as exc:
            return None, f"The file is malformed: {exc}"
        except OSError as exc:
            return None, f"File error: {exc}"

    @staticmethod
    def _summary(kind, imported, skipped, errors):
        text = f"Imported {imported} {kind}, skipped {skipped} existing, {len(errors)} failed."
        if errors:
            text += " First problems: " + "; ".join(errors[:3])
        log_operation(f"import_{kind}", _operator(), text)
        return True, text

    def import_users(self, path):
        """Import users from JSON or CSV. Returns (success, message)."""
        records, error = self._read_records(path)
        if records is None:
            return False, error
        imported, skipped, errors = 0, 0, []
        for index, raw in enumerate(records, 1):
            if not isinstance(raw, dict):
                errors.append(f"record {index}: not an object")
                continue
            record = _normalize_keys(raw)
            sid = _text(record.get("studentid"))
            if user_service.get_user_by_id(sid) is not None:
                skipped += 1
                continue
            password = "" if record.get("password") is None else str(record.get("password"))
            if not password:
                errors.append(f"record {index}: missing password")
                continue
            ok, message = user_service.register_user(
                sid, _text(record.get("name")), password, _text(record.get("tel")) or None
            )
            if not ok:
                errors.append(f"record {index}: {message}")
                continue
            if _text(record.get("isadmin")).lower() in ("1", "true", "yes", "y"):
                user_service.set_role(sid, True)
            imported += 1
        return self._summary("users", imported, skipped, errors)

    def import_books(self, path):
        """Import books from JSON or CSV. Returns (success, message)."""
        records, error = self._read_records(path)
        if records is None:
            return False, error
        imported, skipped, errors = 0, 0, []
        for index, raw in enumerate(records, 1):
            if not isinstance(raw, dict):
                errors.append(f"record {index}: not an object")
                continue
            record = _normalize_keys(raw)
            bid = _text(record.get("bookid"))
            if bid and book_service.get_book_by_id(bid) is not None:
                skipped += 1
                continue
            ok, message = book_service.add_book(
                _text(record.get("bookname")),
                bid,
                _text(record.get("auth")),
                _text(record.get("category")) or None,
                _text(record.get("publisher")) or None,
                _text(record.get("publishtime")) or None,
                _text(record.get("numstorage")) or "0",
            )
            if not ok:
                errors.append(f"record {index}: {message}")
                continue
            imported += 1
        return self._summary("books", imported, skipped, errors)


data_io_service = DataIOService()
