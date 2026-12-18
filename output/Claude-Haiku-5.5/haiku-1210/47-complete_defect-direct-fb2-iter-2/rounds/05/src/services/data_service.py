"""Import and export of user and book data (JSON and CSV)."""
import csv
import json
import os
from datetime import datetime

from config.settings import FILE_PATHS
from services.book_service import book_service
from services.user_service import user_service
from utils.logger import log_error, log_operation

USER_EXPORT_FIELDS = ["StudentId", "Name", "IsAdmin", "tel", "CreateTime", "UpdateTime"]


def _default_path(name, extension):
    stamp = datetime.now().strftime("%Y%m%d_%H%M%S")
    return os.path.join(FILE_PATHS["export_dir"], f"{name}_{stamp}.{extension}")


def _os_error_text(exc):
    if isinstance(exc, FileNotFoundError):
        return "file or directory not found"
    if isinstance(exc, PermissionError):
        return "permission denied"
    return "file operation failed"


def _pick(record, keys):
    for key in keys:
        value = record.get(key)
        if value is not None and str(value).strip() != "":
            return str(value).strip()
    return None


class DataService:
    def export_users_csv(self, file_path=None):
        path = file_path or _default_path("users", "csv")
        users = user_service.get_all_users()
        try:
            os.makedirs(os.path.dirname(os.path.abspath(path)), exist_ok=True)
            with open(path, "w", newline="", encoding="utf-8-sig") as handle:
                writer = csv.DictWriter(handle, fieldnames=USER_EXPORT_FIELDS, extrasaction="ignore")
                writer.writeheader()
                writer.writerows(users)
        except (OSError, csv.Error) as exc:
            log_error("EXPORT_USERS", str(exc))
            return False, f"Export failed: {_os_error_text(exc)}."
        log_operation("EXPORT_USERS", "system", f"{len(users)} records -> {path}")
        return True, f"Exported {len(users)} users (passwords excluded) to {path}."

    def export_books_json(self, file_path=None):
        path = file_path or _default_path("books", "json")
        books = book_service.get_all_books()
        try:
            os.makedirs(os.path.dirname(os.path.abspath(path)), exist_ok=True)
            with open(path, "w", encoding="utf-8") as handle:
                json.dump(books, handle, ensure_ascii=False, indent=2, default=str)
        except (OSError, TypeError, ValueError) as exc:
            log_error("EXPORT_BOOKS", str(exc))
            return False, f"Export failed: {_os_error_text(exc)}."
        log_operation("EXPORT_BOOKS", "system", f"{len(books)} records -> {path}")
        return True, f"Exported {len(books)} books to {path}."

    def _load_records(self, path):
        """Return (records, error_message). Supports .json (list of objects) and .csv (header row)."""
        extension = os.path.splitext(path)[1].lower()
        if extension not in (".json", ".csv"):
            return None, "Unsupported file type. Use a .json or .csv file."
        try:
            with open(path, "r", encoding="utf-8-sig", newline="") as handle:
                if extension == ".json":
                    data = json.load(handle)
                    if isinstance(data, dict):
                        data = next((value for value in data.values() if isinstance(value, list)), None)
                    if not isinstance(data, list):
                        return None, "JSON file must contain a list of records."
                else:
                    data = list(csv.DictReader(handle))
        except FileNotFoundError:
            return None, "File not found."
        except PermissionError:
            return None, "Permission denied while reading the file."
        except OSError as exc:
            log_error("IMPORT_READ", str(exc))
            return None, "Unable to read the file."
        except (ValueError, csv.Error) as exc:
            log_error("IMPORT_PARSE", str(exc))
            return None, "File content is malformed (invalid JSON or CSV)."
        records = [item for item in data if isinstance(item, dict)]
        if not records:
            return None, "No valid records were found in the file."
        return records, ""

    def import_books(self, file_path):
        records, error = self._load_records(file_path)
        if error:
            return False, error
        added, failures = 0, []
        for index, record in enumerate(records, start=1):
            ok, message = book_service.add_book(
                book_name=_pick(record, ("BookName", "book_name", "title", "Title")),
                book_id=_pick(record, ("BookId", "book_id", "isbn", "ISBN")),
                auth=_pick(record, ("Auth", "author", "Author")),
                category=_pick(record, ("Category", "category")),
                publisher=_pick(record, ("Publisher", "publisher")),
                publish_time=_pick(record, ("PublishTime", "publish_time")),
                num_storage=_pick(record, ("NumStorage", "num_storage", "stock", "quantity")) or "0",
            )
            if ok:
                added += 1
            else:
                failures.append(f"record {index}: {message}")
        summary = f"Imported {added} of {len(records)} book record(s). Failed: {len(failures)}."
        for line in failures[:5]:
            summary += f"\n    - {line}"
        log_operation("IMPORT_BOOKS", "system", f"added={added} failed={len(failures)}")
        return added > 0, summary

    def import_users(self, file_path):
        records, error = self._load_records(file_path)
        if error:
            return False, error
        added, failures = 0, []
        for index, record in enumerate(records, start=1):
            sid = _pick(record, ("StudentId", "student_id"))
            ok, message = user_service.register_user(
                student_id=sid,
                name=_pick(record, ("Name", "name")),
                password=_pick(record, ("Password", "password")),
                tel=_pick(record, ("tel", "Tel", "contact")),
            )
            if ok:
                role = _pick(record, ("IsAdmin", "is_admin"))
                if role is not None and role in ("1", "true", "True"):
                    user_service.set_user_role(sid, True)
                added += 1
            else:
                failures.append(f"record {index}: {message}")
        summary = f"Imported {added} of {len(records)} user record(s). Failed: {len(failures)}."
        for line in failures[:5]:
            summary += f"\n    - {line}"
        log_operation("IMPORT_USERS", "system", f"added={added} failed={len(failures)}")
        return added > 0, summary


data_service = DataService()
