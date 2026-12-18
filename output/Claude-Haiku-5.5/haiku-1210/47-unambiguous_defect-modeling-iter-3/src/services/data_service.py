"""Import and export of user and book data in JSON and CSV formats."""
import csv
import json
import os
import re
from datetime import datetime

from config.settings import EXPORT_DIR
from services.book_service import book_service
from services.user_service import user_service
from utils.logger import log_error, log_operation
from utils.validators import validator

BOOK_FIELDS = ("book_name", "book_id", "author", "category", "publisher", "publish_time", "num_storage")
USER_FIELDS = ("student_id", "name", "password_hash", "is_admin", "tel")
BOOK_ALIASES = {
    "book_name": ("book_name", "BookName", "bookName", "title"),
    "book_id": ("book_id", "BookId", "bookId", "id", "isbn"),
    "author": ("author", "Auth", "auth"),
    "category": ("category", "Category"),
    "publisher": ("publisher", "Publisher"),
    "publish_time": ("publish_time", "PublishTime", "publishTime", "publication_date"),
    "num_storage": ("num_storage", "NumStorage", "stock", "quantity"),
}
USER_ALIASES = {
    "student_id": ("student_id", "StudentId", "studentId"),
    "name": ("name", "Name"),
    "password": ("password", "Password", "password_hash"),
    "is_admin": ("is_admin", "IsAdmin", "isAdmin"),
    "tel": ("tel", "Tel", "contact"),
}
_MD5_PATTERN = re.compile(r"[0-9a-fA-F]{32}")


def _pick(record, aliases) -> str:
    for key in aliases:
        value = record.get(key)
        if value is not None and str(value).strip() != "":
            return str(value).strip()
    return ""


def _file_error(exc, path) -> str:
    if isinstance(exc, FileNotFoundError):
        return f"File or directory not found: {path}"
    if isinstance(exc, PermissionError):
        return f"Permission denied: {path}"
    return f"File operation failed for {path}: {exc.strerror or exc.__class__.__name__}"


def _summary(kind, imported, merged, skipped, problems) -> str:
    lines = [f"Import of {kind} finished: {imported} added, {merged} merged, {skipped} skipped."]
    lines += [f"  - {problem}" for problem in problems[:10]]
    if len(problems) > 10:
        lines.append(f"  ... {len(problems) - 10} more problem(s) not shown.")
    return "\n".join(lines)


class DataService:
    # ----- helpers -----------------------------------------------------------
    @staticmethod
    def _default_path(prefix, ext) -> str:
        os.makedirs(EXPORT_DIR, exist_ok=True)
        return os.path.join(EXPORT_DIR, f"{prefix}_{datetime.now():%Y%m%d_%H%M%S}.{ext}")

    @staticmethod
    def _write_records(path, records, fmt, fields, root_key) -> None:
        if fmt == "json":
            payload = {"exported_at": datetime.now().isoformat(timespec="seconds"),
                       "count": len(records), root_key: records}
            with open(path, "w", encoding="utf-8") as handle:
                json.dump(payload, handle, ensure_ascii=False, indent=2)
        else:
            with open(path, "w", newline="", encoding="utf-8-sig") as handle:
                writer = csv.DictWriter(handle, fieldnames=list(fields))
                writer.writeheader()
                writer.writerows(records)

    def _export(self, kind, fmt, records, fields, root_key, path):
        fmt = (fmt or "").lower()
        if fmt not in ("csv", "json"):
            return False, "Unsupported format. Use csv or json."
        try:
            target = path or self._default_path(kind, fmt)
            self._write_records(target, records, fmt, fields, root_key)
        except OSError as exc:
            log_error(f"export {kind}", str(exc))
            return False, _file_error(exc, path or EXPORT_DIR)
        log_operation(f"export {kind}", "admin", f"format={fmt} count={len(records)}")
        return True, f"Exported {len(records)} {kind} record(s) to {target}."

    def _load_records(self, path):
        ext = os.path.splitext(path)[1].lower()
        if ext == ".json":
            with open(path, "r", encoding="utf-8-sig") as handle:
                data = json.load(handle)
            if isinstance(data, dict):
                for key in ("books", "users", "records", "items"):
                    if isinstance(data.get(key), list):
                        data = data[key]
                        break
                else:
                    raise ValueError("The JSON file does not contain a list of records.")
            if not isinstance(data, list):
                raise ValueError("The JSON file does not contain a list of records.")
            return [record for record in data if isinstance(record, dict)]
        if ext == ".csv":
            with open(path, "r", newline="", encoding="utf-8-sig") as handle:
                rows = []
                for row in csv.DictReader(handle):
                    cleaned = {}
                    for key, value in row.items():
                        if key is None:
                            continue
                        cleaned[key.strip()] = value.strip() if isinstance(value, str) else (value or "")
                    rows.append(cleaned)
                return rows
        raise ValueError("Unsupported file type. Use a .json or .csv file.")

    def _safe_load(self, path):
        path = (path or "").strip().strip('"').strip("'")
        if not path:
            return None, "No file path was provided.", path
        try:
            return self._load_records(path), "", path
        except FileNotFoundError:
            return None, f"File not found: {path}", path
        except PermissionError:
            return None, f"Permission denied while reading: {path}", path
        except (json.JSONDecodeError, csv.Error, UnicodeDecodeError):
            return None, "The file could not be parsed. Check that it is valid JSON or CSV.", path
        except ValueError as exc:
            return None, str(exc), path
        except OSError as exc:
            return None, _file_error(exc, path), path

    # ----- export ------------------------------------------------------------
    def export_users(self, fmt="csv", path=None):
        records = [{"student_id": u.student_id, "name": u.name, "password_hash": u.password,
                    "is_admin": u.is_admin, "tel": u.tel or ""}
                   for u in user_service.get_all_users()]
        return self._export("users", fmt, records, USER_FIELDS, "users", path)

    def export_books(self, fmt="json", path=None):
        records = [{"book_name": b.book_name, "book_id": b.book_id, "author": b.auth,
                    "category": b.category or "", "publisher": b.publisher or "",
                    "publish_time": b.publish_time or "", "num_storage": b.num_storage}
                   for b in book_service.get_all_books()]
        return self._export("books", fmt, records, BOOK_FIELDS, "books", path)

    # ----- import ------------------------------------------------------------
    def import_books(self, path):
        records, error, path = self._safe_load(path)
        if records is None:
            return False, error
        imported = merged = skipped = 0
        problems = []
        for index, record in enumerate(records, start=1):
            bid = _pick(record, BOOK_ALIASES["book_id"])
            name = _pick(record, BOOK_ALIASES["book_name"])
            author = _pick(record, BOOK_ALIASES["author"])
            category = _pick(record, BOOK_ALIASES["category"])
            publisher = _pick(record, BOOK_ALIASES["publisher"])
            publish_time = _pick(record, BOOK_ALIASES["publish_time"])
            quantity = _pick(record, BOOK_ALIASES["num_storage"]) or "0"
            ok, qty_error = validator.validate_non_negative_int(quantity, "Stock quantity")
            if not ok:
                skipped += 1
                problems.append(f"record {index}: {qty_error}")
                continue
            existing = book_service.get_book_by_id(bid) if bid else None
            if existing is not None:
                if int(quantity) > 0:
                    ok, msg = book_service.increase_stock(bid, quantity)
                    if ok:
                        merged += 1
                    else:
                        skipped += 1
                        problems.append(f"record {index}: {msg}")
                else:
                    skipped += 1
                    problems.append(f"record {index}: book {bid} already exists")
                continue
            ok, msg = book_service.add_book(name, bid, author, category or None,
                                            publisher or None, publish_time or None, quantity)
            if ok:
                imported += 1
            else:
                skipped += 1
                problems.append(f"record {index}: {msg}")
        log_operation("import books", "admin", f"file={path} added={imported} merged={merged}")
        return True, _summary("books", imported, merged, skipped, problems)

    def import_users(self, path):
        records, error, path = self._safe_load(path)
        if records is None:
            return False, error
        imported = skipped = 0
        problems = []
        for index, record in enumerate(records, start=1):
            sid = _pick(record, USER_ALIASES["student_id"])
            name = _pick(record, USER_ALIASES["name"])
            password = _pick(record, USER_ALIASES["password"])
            tel = _pick(record, USER_ALIASES["tel"])
            flag_text = _pick(record, USER_ALIASES["is_admin"]).lower()
            is_admin = flag_text in ("1", "true", "yes", "y", "admin")
            is_hash = bool(_MD5_PATTERN.fullmatch(password))
            ok, msg = user_service.create_user(sid, name, password, tel or None,
                                               is_admin=is_admin, password_is_hash=is_hash)
            if ok:
                imported += 1
            else:
                skipped += 1
                problems.append(f"record {index}: {msg}")
        log_operation("import users", "admin", f"file={path} added={imported}")
        return True, _summary("users", imported, 0, skipped, problems)


data_service = DataService()
