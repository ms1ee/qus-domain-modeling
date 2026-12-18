"""Import and export of user and book data in JSON and CSV formats."""
import csv
import json
import os
import time

from config.settings import FILE_PATHS
from services.auth_service import current_actor
from services.book_service import book_service
from services.user_service import user_service
from utils.database import db_manager, safe_operation
from utils.logger import log_error, log_operation
from utils.validators import clean_text

USER_EXPORT_COLUMNS = ("StudentId", "Name", "IsAdmin", "tel", "CreateTime")
BOOK_EXPORT_COLUMNS = ("BookName", "BookId", "Auth", "Category", "Publisher",
                       "PublishTime", "NumStorage", "NumCanBorrow", "NumBookinged")
_LIST_KEYS = ("users", "books", "records", "data", "items")


def _pick(record, *keys):
    lowered = {str(k).strip().lower(): v for k, v in record.items()}
    for key in keys:
        value = lowered.get(key.lower())
        if value is not None and clean_text(value) != "":
            return clean_text(value)
    return ""


def _truthy(text):
    return str(text).strip().lower() in ("1", "true", "yes", "y", "admin")


def _read_records(path):
    ext = os.path.splitext(path)[1].lower()
    if ext == ".json":
        with open(path, "r", encoding="utf-8-sig") as handle:
            data = json.load(handle)
        if isinstance(data, dict):
            for key in _LIST_KEYS:
                if isinstance(data.get(key), list):
                    data = data[key]
                    break
        if not isinstance(data, list):
            raise ValueError("JSON file must contain a list of records.")
        records = [item for item in data if isinstance(item, dict)]
        if len(records) != len(data):
            raise ValueError("Every JSON record must be an object.")
        return records
    if ext == ".csv":
        with open(path, "r", encoding="utf-8-sig", newline="") as handle:
            reader = csv.DictReader(handle)
            return [dict(row) for row in reader if row]
    raise ValueError("Unsupported file type. Use a .json or .csv file.")


class DataIOService:
    @staticmethod
    def _target_path(prefix, extension, path=None):
        if path:
            target = os.path.abspath(path)
        else:
            stamp = time.strftime("%Y%m%d_%H%M%S")
            target = os.path.join(FILE_PATHS["export_dir"], f"{prefix}_{stamp}.{extension}")
        directory = os.path.dirname(target)
        if directory:
            os.makedirs(directory, exist_ok=True)
        return target

    @staticmethod
    def _write(target, fmt, rows, columns):
        if fmt == "csv":
            with open(target, "w", encoding="utf-8", newline="") as handle:
                writer = csv.DictWriter(handle, fieldnames=list(columns))
                writer.writeheader()
                for row in rows:
                    writer.writerow({c: row.get(c) for c in columns})
        else:
            payload = [{c: row.get(c) for c in columns} for row in rows]
            with open(target, "w", encoding="utf-8") as handle:
                json.dump(payload, handle, ensure_ascii=False, indent=2)

    def _export(self, prefix, fmt, path, columns, sql):
        fmt = (fmt or "").lower()
        if fmt not in ("csv", "json"):
            return False, "Unsupported export format. Use csv or json."
        try:
            rows = db_manager.execute_query(sql)
            target = self._target_path(prefix, fmt, path)
            self._write(target, fmt, rows, columns)
        except OSError as exc:
            log_error("export", str(exc))
            return False, f"File operation failed: {exc.strerror or exc}. Check the path and permissions."
        log_operation("export", current_actor(), f"{prefix} -> {target}")
        return True, f"Exported {len(rows)} record(s) to {target}"

    @safe_operation()
    def export_users(self, fmt="csv", path=None):
        """Export user data (never includes passwords)."""
        sql = f"SELECT {', '.join(USER_EXPORT_COLUMNS)} FROM user ORDER BY StudentId"
        return self._export("users", fmt, path, USER_EXPORT_COLUMNS, sql)

    @safe_operation()
    def export_books(self, fmt="json", path=None):
        """Export book data."""
        sql = f"SELECT {', '.join(BOOK_EXPORT_COLUMNS)} FROM book ORDER BY BookId"
        return self._export("books", fmt, path, BOOK_EXPORT_COLUMNS, sql)

    @safe_operation()
    def import_users(self, path):
        """Import users from JSON or CSV. Each record needs StudentId, Name and Password."""
        try:
            records = _read_records(path)
        except FileNotFoundError:
            return False, f"File not found: {path}"
        except PermissionError:
            return False, f"Permission denied when reading: {path}"
        except (json.JSONDecodeError, UnicodeDecodeError) as exc:
            return False, f"File content could not be parsed: {exc}"
        except ValueError as exc:
            return False, str(exc)
        except OSError as exc:
            return False, f"File operation failed: {exc}"
        added, skipped, errors = 0, 0, []
        for index, record in enumerate(records, start=1):
            sid = _pick(record, "StudentId", "student_id", "id")
            name = _pick(record, "Name", "name")
            password = _pick(record, "Password", "password")
            tel = _pick(record, "tel", "Tel", "contact", "phone")
            ok, msg = user_service.register_user(sid, name, password, tel or None)
            if not ok:
                skipped += 1
                if len(errors) < 5:
                    errors.append(f"record {index}: {msg}")
                continue
            added += 1
            if _truthy(_pick(record, "IsAdmin", "is_admin", "role")):
                user_service.set_user_role(sid, True)
        summary = f"User import finished: {added} added, {skipped} skipped."
        if errors:
            summary += " First problems: " + " | ".join(errors)
        log_operation("import_users", current_actor(), f"file={path} added={added} skipped={skipped}")
        return True, summary

    @safe_operation()
    def import_books(self, path):
        """Import books from JSON or CSV. Duplicate book IDs are skipped."""
        try:
            records = _read_records(path)
        except FileNotFoundError:
            return False, f"File not found: {path}"
        except PermissionError:
            return False, f"Permission denied when reading: {path}"
        except (json.JSONDecodeError, UnicodeDecodeError) as exc:
            return False, f"File content could not be parsed: {exc}"
        except ValueError as exc:
            return False, str(exc)
        except OSError as exc:
            return False, f"File operation failed: {exc}"
        added, skipped, errors = 0, 0, []
        for index, record in enumerate(records, start=1):
            ok, msg = book_service.add_book(
                book_name=_pick(record, "BookName", "title", "name"),
                book_id=_pick(record, "BookId", "book_id", "isbn", "id"),
                auth=_pick(record, "Auth", "author"),
                category=_pick(record, "Category", "category") or None,
                publisher=_pick(record, "Publisher", "publisher") or None,
                publish_time=_pick(record, "PublishTime", "publish_time", "publication_date") or None,
                num_storage=_pick(record, "NumStorage", "stock", "quantity", "num_storage") or 0,
            )
            if not ok:
                skipped += 1
                if len(errors) < 5:
                    errors.append(f"record {index}: {msg}")
                continue
            added += 1
        summary = f"Book import finished: {added} added, {skipped} skipped."
        if errors:
            summary += " First problems: " + " | ".join(errors)
        log_operation("import_books", current_actor(), f"file={path} added={added} skipped={skipped}")
        return True, summary


data_io_service = DataIOService()
