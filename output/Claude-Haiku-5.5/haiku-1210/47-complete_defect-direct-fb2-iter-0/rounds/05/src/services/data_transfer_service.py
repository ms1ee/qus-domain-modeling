"""Import and export of user and book data in CSV and JSON formats."""
import csv
import json
import os
from datetime import datetime

from config import settings
from services.auth_service import current_operator_id
from services.book_service import book_service
from services.user_service import user_service
from utils.database import db_manager
from utils.logger import log_error, log_operation

USER_EXPORT_FIELDS = ["StudentId", "Name", "IsAdmin", "tel", "CreateTime"]
BOOK_EXPORT_FIELDS = ["BookName", "BookId", "Auth", "Category", "Publisher", "PublishTime",
                      "NumStorage", "NumCanBorrow", "NumBookinged"]


def _default_path(kind, extension):
    stamp = datetime.now().strftime("%Y%m%d_%H%M%S")
    return os.path.join(settings.FILE_PATHS["export_dir"], f"{kind}_{stamp}.{extension}")


def _describe_os_error(exc, path):
    if isinstance(exc, FileNotFoundError):
        return f"File or directory not found: {path}"
    if isinstance(exc, PermissionError):
        return f"Permission denied: {path}"
    return "File operation failed. See logs/system.log for details."


def _pick(record, *keys):
    for key in keys:
        if key in record and record[key] is not None:
            return str(record[key]).strip()
    return ""


class DataTransferService:
    """Exports user/book data and imports records from JSON or CSV files."""

    def export_users_csv(self, path=None):
        """Export user data (without password hashes) as CSV. Returns (bool, str)."""
        rows = db_manager.execute_query(
            f"SELECT {', '.join(USER_EXPORT_FIELDS)} FROM user ORDER BY StudentId"
        )
        target = path or _default_path("users", "csv")
        try:
            os.makedirs(os.path.dirname(os.path.abspath(target)), exist_ok=True)
            with open(target, "w", newline="", encoding="utf-8-sig") as handle:
                writer = csv.DictWriter(handle, fieldnames=USER_EXPORT_FIELDS, extrasaction="ignore")
                writer.writeheader()
                writer.writerows(rows)
        except OSError as exc:
            log_error("EXPORT_USERS", f"{exc}")
            return False, _describe_os_error(exc, target)
        except csv.Error as exc:
            log_error("EXPORT_USERS", f"{exc}")
            return False, "Export failed: CSV formatting error."
        log_operation("EXPORT_USERS", current_operator_id(), f"{len(rows)} rows to {target}")
        return True, f"Exported {len(rows)} user record(s) to {target}"

    def export_books_json(self, path=None):
        """Export book data as JSON. Returns (bool, str)."""
        rows = book_service.get_all_books()
        records = [{key: row.get(key) for key in BOOK_EXPORT_FIELDS} for row in rows]
        target = path or _default_path("books", "json")
        try:
            os.makedirs(os.path.dirname(os.path.abspath(target)), exist_ok=True)
            with open(target, "w", encoding="utf-8") as handle:
                json.dump(records, handle, ensure_ascii=False, indent=2)
        except (OSError, TypeError, ValueError) as exc:
            log_error("EXPORT_BOOKS", f"{exc}")
            return False, _describe_os_error(exc, target) if isinstance(exc, OSError) else "Export failed."
        log_operation("EXPORT_BOOKS", current_operator_id(), f"{len(records)} rows to {target}")
        return True, f"Exported {len(records)} book record(s) to {target}"

    def _read_records(self, path):
        if not path:
            return None, "No file path was given."
        extension = os.path.splitext(path)[1].lower()
        try:
            if extension == ".json":
                with open(path, "r", encoding="utf-8") as handle:
                    data = json.load(handle)
                if isinstance(data, dict):
                    for key in ("users", "books", "records", "data"):
                        if isinstance(data.get(key), list):
                            data = data[key]
                            break
                if not isinstance(data, list):
                    return None, "JSON file must contain a list of records."
                records = [item for item in data if isinstance(item, dict)]
            elif extension == ".csv":
                with open(path, "r", newline="", encoding="utf-8-sig") as handle:
                    records = list(csv.DictReader(handle))
            else:
                return None, "Unsupported file type. Use a .json or .csv file."
            return records, ""
        except FileNotFoundError:
            return None, f"File not found: {path}"
        except PermissionError:
            return None, f"Permission denied: {path}"
        except (ValueError, csv.Error) as exc:
            log_error("IMPORT_PARSE", f"{exc}")
            return None, "The file could not be parsed. Check its format."
        except OSError as exc:
            log_error("IMPORT_READ", f"{exc}")
            return None, "The file could not be read due to an I/O error."

    def import_books(self, path):
        """Import books from JSON or CSV. Returns (bool, str) with a summary."""
        records, error = self._read_records(path)
        if error:
            return False, error
        if not records:
            return False, "The file contains no records."
        added, failures = 0, []
        for index, record in enumerate(records, start=1):
            ok, message = book_service.add_book(
                _pick(record, "BookName", "book_name", "title"),
                _pick(record, "BookId", "book_id"),
                _pick(record, "Auth", "auth", "author"),
                _pick(record, "Category", "category") or None,
                _pick(record, "Publisher", "publisher") or None,
                _pick(record, "PublishTime", "publish_time") or None,
                _pick(record, "NumStorage", "num_storage", "stock") or 0,
            )
            if ok:
                added += 1
            else:
                failures.append(f"record {index}: {message}")
        summary = f"Import finished: {added} book(s) added, {len(failures)} failed."
        for line in failures[:10]:
            summary += f"\n  - {line}"
        if len(failures) > 10:
            summary += f"\n  ... and {len(failures) - 10} more failures."
        log_operation("IMPORT_BOOKS", current_operator_id(), f"added={added} failed={len(failures)}")
        return True, summary

    def import_users(self, path):
        """Import users from JSON or CSV. Passwords in the file are plain text and are hashed. Returns (bool, str)."""
        records, error = self._read_records(path)
        if error:
            return False, error
        if not records:
            return False, "The file contains no records."
        added, failures = 0, []
        for index, record in enumerate(records, start=1):
            sid = _pick(record, "StudentId", "student_id")
            ok, message = user_service.register_user(
                sid,
                _pick(record, "Name", "name"),
                _pick(record, "Password", "password") or None,
                _pick(record, "tel", "Tel", "contact") or None,
            )
            if ok:
                added += 1
                if _pick(record, "IsAdmin", "is_admin") == "1":
                    user_service.set_user_role(sid, 1)
            else:
                failures.append(f"record {index}: {message}")
        summary = f"Import finished: {added} user(s) added, {len(failures)} failed."
        for line in failures[:10]:
            summary += f"\n  - {line}"
        if len(failures) > 10:
            summary += f"\n  ... and {len(failures) - 10} more failures."
        log_operation("IMPORT_USERS", current_operator_id(), f"added={added} failed={len(failures)}")
        return True, summary


data_transfer_service = DataTransferService()
