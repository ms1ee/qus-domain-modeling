"""Import and export of user and book data in JSON and CSV formats."""

import csv
import json
import os

from services.auth_service import auth_service
from services.book_service import book_service
from services.user_service import user_service
from utils.logger import log_error, log_operation

USER_EXPORT_FIELDS = ["StudentId", "Name", "IsAdmin", "tel"]
BOOK_EXPORT_FIELDS = ["BookName", "BookId", "Auth", "Category", "Publisher",
                      "PublishTime", "NumStorage", "NumCanBorrow", "NumBookinged"]
SUPPORTED_EXTENSIONS = (".csv", ".json")


def _normalize_key(key) -> str:
    return "".join(ch for ch in str(key).lower() if ch.isalnum())


def _normalize_record(record: dict) -> dict:
    return {_normalize_key(k): v for k, v in record.items()}


def _pick(record: dict, *names) -> str:
    for name in names:
        value = record.get(name)
        if value is not None and str(value).strip() != "":
            return str(value).strip()
    return ""


def _read_records(path):
    """Return (records, error_message). records is None on failure."""
    ext = os.path.splitext(path)[1].lower()
    if ext not in SUPPORTED_EXTENSIONS:
        return None, "Unsupported file type. Use .json or .csv."
    try:
        if ext == ".json":
            with open(path, "r", encoding="utf-8") as handle:
                data = json.load(handle)
            if isinstance(data, dict):
                data = next((v for v in data.values() if isinstance(v, list)), None)
            if not isinstance(data, list):
                return None, "JSON file must contain a list of records."
            records = data
        else:
            with open(path, "r", encoding="utf-8-sig", newline="") as handle:
                records = list(csv.DictReader(handle))
    except FileNotFoundError:
        return None, f"File not found: {path}"
    except PermissionError:
        return None, f"Permission denied: {path}"
    except (ValueError, csv.Error) as exc:
        return None, f"Cannot parse file: {exc}"
    except OSError as exc:
        return None, f"File error: {exc}"
    return records, ""


def _write_records(path, rows, fields):
    ext = os.path.splitext(path)[1].lower()
    if ext not in SUPPORTED_EXTENSIONS:
        return False, "Unsupported file type. Use .json or .csv."
    try:
        directory = os.path.dirname(os.path.abspath(path))
        os.makedirs(directory, exist_ok=True)
        if ext == ".csv":
            with open(path, "w", encoding="utf-8", newline="") as handle:
                writer = csv.DictWriter(handle, fieldnames=fields)
                writer.writeheader()
                writer.writerows(rows)
        else:
            with open(path, "w", encoding="utf-8") as handle:
                json.dump(rows, handle, ensure_ascii=False, indent=2)
    except PermissionError:
        return False, f"Permission denied: {path}"
    except OSError as exc:
        log_error("export", str(exc))
        return False, f"Could not write file: {exc}"
    return True, f"Exported {len(rows)} record(s) to {path}"


class DataIO:
    """Batch import/export entry points used by the administrator menus."""

    def export_users(self, path):
        rows = [{"StudentId": u.student_id, "Name": u.name,
                 "IsAdmin": u.is_admin, "tel": u.tel or ""}
                for u in user_service.get_all_users()]
        ok, message = _write_records(path, rows, USER_EXPORT_FIELDS)
        if ok:
            log_operation("export_users", auth_service.actor_id(), f"exported users to {path}")
        return ok, message

    def export_books(self, path):
        rows = [book.to_row() for book in book_service.get_all_books()]
        ok, message = _write_records(path, rows, BOOK_EXPORT_FIELDS)
        if ok:
            log_operation("export_books", auth_service.actor_id(), f"exported books to {path}")
        return ok, message

    def import_users(self, path):
        records, error = _read_records(path)
        if records is None:
            return False, error
        added, failures = 0, []
        for index, record in enumerate(records, start=1):
            if not isinstance(record, dict):
                failures.append(f"record {index}: not an object")
                continue
            norm = _normalize_record(record)
            sid = _pick(norm, "studentid", "id", "userid")
            name = _pick(norm, "name", "username")
            password = _pick(norm, "password", "pwd")
            tel = _pick(norm, "tel", "contact", "phone", "email")
            admin_flag = _pick(norm, "isadmin", "admin").lower() in ("1", "true", "yes", "y")
            ok, message = user_service.register_user(sid, name, password, tel or None)
            if not ok:
                failures.append(f"record {index} ({sid or 'no id'}): {message}")
                continue
            if admin_flag:
                user_service.set_admin(sid, True)
            added += 1
        log_operation("import_users", auth_service.actor_id(), f"imported {added} users from {path}")
        return True, _summary("user", added, failures)

    def import_books(self, path):
        records, error = _read_records(path)
        if records is None:
            return False, error
        added, failures = 0, []
        for index, record in enumerate(records, start=1):
            if not isinstance(record, dict):
                failures.append(f"record {index}: not an object")
                continue
            norm = _normalize_record(record)
            title = _pick(norm, "bookname", "title")
            bid = _pick(norm, "bookid", "isbn", "id")
            author = _pick(norm, "auth", "author")
            category = _pick(norm, "category")
            publisher = _pick(norm, "publisher")
            publish_time = _pick(norm, "publishtime", "publishdate", "publicationtime")
            stock = _pick(norm, "numstorage", "stock", "quantity") or "0"
            ok, message = book_service.add_book(title, bid, author, category or None,
                                                publisher or None, publish_time or None, stock)
            if not ok:
                failures.append(f"record {index} ({bid or 'no id'}): {message}")
                continue
            added += 1
        log_operation("import_books", auth_service.actor_id(), f"imported {added} books from {path}")
        return True, _summary("book", added, failures)


def _summary(kind, added, failures) -> str:
    text = f"Imported {added} {kind}(s); {len(failures)} record(s) failed."
    if failures:
        text += "\n  " + "\n  ".join(failures[:5])
        if len(failures) > 5:
            text += f"\n  ... and {len(failures) - 5} more"
    return text


data_io = DataIO()
