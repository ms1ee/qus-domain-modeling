"""Data import and export in JSON and CSV formats."""

import csv
import datetime
import json
import os
import re

from config.settings import FILE_PATHS, ensure_directories
from services.book_service import book_service
from services.user_service import current_actor, user_service
from utils.logger import log_error, log_operation

_USER_EXPORT_FIELDS = ["StudentId", "Name", "IsAdmin", "tel", "CreateTime", "UpdateTime"]
_BOOK_EXPORT_FIELDS = ["BookId", "BookName", "Auth", "Category", "Publisher", "PublishTime",
                       "NumStorage", "NumCanBorrow", "NumBookinged"]


def _norm(key):
    return re.sub(r"[^a-z]", "", str(key).lower())


def _pick(record, *names):
    for name in names:
        value = record.get(name)
        if value not in (None, ""):
            return value
    return None


def _parse_flag(value):
    return 1 if str(value).strip().lower() in ("1", "true", "yes", "y", "admin") else 0


def _default_path(kind, extension):
    stamp = datetime.datetime.now().strftime("%Y%m%d_%H%M%S")
    ensure_directories()
    return os.path.join(FILE_PATHS["export_dir"], f"{kind}_{stamp}.{extension}")


def _file_error(exc):
    if isinstance(exc, FileNotFoundError):
        return f"File not found: {exc.filename or exc}"
    if isinstance(exc, PermissionError):
        return f"Permission denied: {exc.filename or exc}"
    return f"File error: {exc}"


class ImportExportService:

    def _write_records(self, records, fields, fmt, path):
        if fmt == "csv":
            with open(path, "w", encoding="utf-8-sig", newline="") as handle:
                writer = csv.DictWriter(handle, fieldnames=fields)
                writer.writeheader()
                writer.writerows(records)
        else:
            with open(path, "w", encoding="utf-8") as handle:
                json.dump(records, handle, ensure_ascii=False, indent=2)

    def export_users(self, fmt="csv", path=None):
        """Export user data (passwords are never exported). Returns (bool, message)."""
        fmt = (fmt or "csv").lower()
        if fmt not in ("csv", "json"):
            return False, "Unsupported format. Use csv or json."
        try:
            records = [{
                "StudentId": user.student_id,
                "Name": user.name,
                "IsAdmin": user.is_admin,
                "tel": user.contact or "",
                "CreateTime": user.create_time or "",
                "UpdateTime": user.update_time or "",
            } for user in user_service.get_all_users()]
            target = path or _default_path("users", fmt)
            self._write_records(records, _USER_EXPORT_FIELDS, fmt, target)
            log_operation("DATA_EXPORT", current_actor(), f"exported {len(records)} users to {target}")
            return True, f"Exported {len(records)} user(s) to {target}"
        except OSError as exc:
            log_error("export_users", str(exc))
            return False, _file_error(exc)

    def export_books(self, fmt="json", path=None):
        """Export book data. Returns (bool, message)."""
        fmt = (fmt or "json").lower()
        if fmt not in ("csv", "json"):
            return False, "Unsupported format. Use json or csv."
        try:
            records = [{
                "BookId": book.book_id,
                "BookName": book.title,
                "Auth": book.author,
                "Category": book.category or "",
                "Publisher": book.publisher or "",
                "PublishTime": book.publish_time or "",
                "NumStorage": book.num_storage,
                "NumCanBorrow": book.num_can_borrow,
                "NumBookinged": book.num_booked,
            } for book in book_service.get_all_books()]
            target = path or _default_path("books", fmt)
            self._write_records(records, _BOOK_EXPORT_FIELDS, fmt, target)
            log_operation("DATA_EXPORT", current_actor(), f"exported {len(records)} books to {target}")
            return True, f"Exported {len(records)} book(s) to {target}"
        except OSError as exc:
            log_error("export_books", str(exc))
            return False, _file_error(exc)

    def _read_records(self, path, hints):
        """Read a JSON list (or a dict containing a list under a hinted key) or a CSV file."""
        if not path or not str(path).strip():
            return None, "No file path was given."
        path = str(path).strip().strip('"')
        extension = os.path.splitext(path)[1].lower()
        try:
            if extension == ".json":
                with open(path, "r", encoding="utf-8-sig") as handle:
                    data = json.load(handle)
                if isinstance(data, dict):
                    chosen = None
                    for key, value in data.items():
                        if key.lower() in hints and isinstance(value, list):
                            chosen = value
                            break
                    if chosen is None:
                        lists = [value for value in data.values() if isinstance(value, list)]
                        chosen = lists[0] if lists else None
                    data = chosen
                if not isinstance(data, list):
                    return None, "JSON file must contain a list of records."
                return [item for item in data if isinstance(item, dict)], ""
            if extension == ".csv":
                with open(path, "r", encoding="utf-8-sig", newline="") as handle:
                    return list(csv.DictReader(handle)), ""
            return None, "Unsupported file type. Use a .json or .csv file."
        except json.JSONDecodeError as exc:
            return None, f"Invalid JSON file: {exc}"
        except (UnicodeDecodeError, csv.Error) as exc:
            return None, f"Cannot parse file: {exc}"
        except OSError as exc:
            log_error("read_records", str(exc))
            return None, _file_error(exc)

    def import_users(self, path):
        """Import users from JSON or CSV. Passwords are hashed on import."""
        records, error = self._read_records(path, ("users", "user"))
        if error:
            return False, error
        imported, problems = 0, []
        for index, record in enumerate(records, start=1):
            norm = {_norm(key): value for key, value in record.items() if key}
            ok, message = user_service.create_user(
                str(_pick(norm, "studentid") or ""),
                str(_pick(norm, "name") or ""),
                str(_pick(norm, "password") or ""),
                tel=str(_pick(norm, "tel", "contact") or "") or None,
                is_admin=_parse_flag(_pick(norm, "isadmin") or 0),
            )
            if ok:
                imported += 1
            else:
                problems.append(f"record {index}: {message}")
        log_operation("DATA_IMPORT", current_actor(),
                      f"imported {imported} users from {path}, {len(problems)} rejected")
        return True, self._summary("user", imported, problems)

    def import_books(self, path):
        """Import books from JSON or CSV using the same validation as manual entry."""
        records, error = self._read_records(path, ("books", "book"))
        if error:
            return False, error
        imported, problems = 0, []
        for index, record in enumerate(records, start=1):
            norm = {_norm(key): value for key, value in record.items() if key}
            stock = _pick(norm, "numstorage", "stock", "quantity")
            ok, message = book_service.add_book(
                str(_pick(norm, "bookname", "title") or ""),
                str(_pick(norm, "bookid") or ""),
                str(_pick(norm, "auth", "author") or ""),
                category=_pick(norm, "category"),
                publisher=_pick(norm, "publisher"),
                publish_time=_pick(norm, "publishtime", "publishdate"),
                num_storage=stock if stock is not None else 0,
            )
            if ok:
                imported += 1
            else:
                problems.append(f"record {index}: {message}")
        log_operation("DATA_IMPORT", current_actor(),
                      f"imported {imported} books from {path}, {len(problems)} rejected")
        return True, self._summary("book", imported, problems)

    @staticmethod
    def _summary(kind, imported, problems):
        text = f"Imported {imported} {kind}(s)."
        if problems:
            text += f" {len(problems)} record(s) rejected. First issues: " + "; ".join(problems[:5])
        return text


import_export_service = ImportExportService()
