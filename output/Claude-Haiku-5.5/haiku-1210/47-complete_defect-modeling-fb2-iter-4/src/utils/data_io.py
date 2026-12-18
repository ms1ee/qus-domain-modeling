"""Import and export of user and book data in JSON and CSV formats."""
import csv
import json
import os
from datetime import datetime

from config.settings import FILE_PATHS
from services.book_service import book_service
from services.user_service import user_service
from utils.logger import log_error, log_operation

USER_EXPORT_FIELDS = ["StudentId", "Name", "IsAdmin", "tel", "CreateTime", "UpdateTime"]
TRUE_VALUES = {"1", "true", "yes", "y", "admin"}


def _export_path(name, extension, path=None):
    if path:
        return path
    directory = FILE_PATHS["export_dir"]
    os.makedirs(directory, exist_ok=True)
    stamp = datetime.now().strftime("%Y%m%d_%H%M%S")
    return os.path.join(directory, f"{name}_{stamp}.{extension}")


def export_users_csv(path=None):
    """Export user data as CSV (password hashes are intentionally excluded). Returns path or None."""
    try:
        target = _export_path("users", "csv", path)
        users = user_service.get_all_users()
        with open(target, "w", newline="", encoding="utf-8-sig") as handle:
            writer = csv.DictWriter(handle, fieldnames=USER_EXPORT_FIELDS, extrasaction="ignore")
            writer.writeheader()
            for user in users:
                writer.writerow(user)
        log_operation("EXPORT_USERS", None, f"{len(users)} users -> {target}")
        return target
    except (OSError, csv.Error) as exc:
        log_error("EXPORT_USERS", str(exc))
        return None


def export_books_json(path=None):
    """Export book data as JSON. Returns path or None."""
    try:
        target = _export_path("books", "json", path)
        books = book_service.get_all_books()
        with open(target, "w", encoding="utf-8") as handle:
            json.dump(books, handle, ensure_ascii=False, indent=2, default=str)
        log_operation("EXPORT_BOOKS", None, f"{len(books)} books -> {target}")
        return target
    except (OSError, TypeError, ValueError) as exc:
        log_error("EXPORT_BOOKS", str(exc))
        return None


def _norm_key(key):
    return str(key).strip().lower().replace("_", "").replace(" ", "")


def _text(value):
    return "" if value is None else str(value).strip()


def _first(record, keys):
    for key in keys:
        value = _text(record.get(key))
        if value:
            return value
    return ""


def _load_records(path):
    extension = os.path.splitext(path)[1].lower()
    if extension == ".json":
        with open(path, "r", encoding="utf-8-sig") as handle:
            data = json.load(handle)
        if isinstance(data, dict):
            for key in ("users", "books", "records", "data"):
                if isinstance(data.get(key), list):
                    data = data[key]
                    break
        if not isinstance(data, list):
            raise ValueError("JSON file must contain a list of records.")
        records = data
    elif extension == ".csv":
        with open(path, "r", newline="", encoding="utf-8-sig") as handle:
            records = list(csv.DictReader(handle))
    else:
        raise ValueError("Unsupported file type. Use .json or .csv.")

    cleaned = []
    for item in records:
        if not isinstance(item, dict):
            raise ValueError("Each record must be an object.")
        cleaned.append({_norm_key(k): v for k, v in item.items() if k is not None})
    return cleaned


def _detect_kind(records):
    keys = set()
    for record in records:
        keys.update(record.keys())
    if "studentid" in keys:
        return "user"
    if "bookid" in keys:
        return "book"
    return None


def _import_users(records):
    success = 0
    skipped = 0
    for record in records:
        sid = _first(record, ["studentid"])
        name = _first(record, ["name"])
        password = _first(record, ["password"])
        tel = _first(record, ["tel"]) or None
        ok, msg = user_service.register_user(sid, name, password, tel)
        if not ok:
            skipped += 1
            log_error("IMPORT_USER", f"{sid or '?'}: {msg}")
            continue
        success += 1
        if _first(record, ["isadmin"]).lower() in TRUE_VALUES:
            user_service.set_admin(sid, True)
    return success, skipped


def _import_books(records):
    success = 0
    skipped = 0
    for record in records:
        stock_text = _first(record, ["numstorage", "stock", "quantity"]) or "0"
        try:
            stock = int(stock_text)
        except ValueError:
            skipped += 1
            log_error("IMPORT_BOOK", f"invalid stock value: {stock_text}")
            continue
        ok, msg = book_service.add_book(
            book_name=_first(record, ["bookname", "title"]),
            book_id=_first(record, ["bookid"]),
            auth=_first(record, ["auth", "author"]),
            category=_first(record, ["category"]) or None,
            publisher=_first(record, ["publisher"]) or None,
            publish_time=_first(record, ["publishtime"]) or None,
            num_storage=stock,
        )
        if ok:
            success += 1
        else:
            skipped += 1
            log_error("IMPORT_BOOK", f"{_first(record, ['bookid']) or '?'}: {msg}")
    return success, skipped


def import_file(path):
    """Import users or books from a JSON or CSV file.

    Returns (success: bool, message: str, imported_count: int).
    """
    try:
        records = _load_records(path)
    except FileNotFoundError:
        return False, f"File not found: {path}", 0
    except PermissionError:
        return False, f"Permission denied reading: {path}", 0
    except (OSError, ValueError, csv.Error) as exc:
        log_error("IMPORT", f"{path}: {exc}")
        return False, f"Could not read the file: {exc}", 0

    if not records:
        return False, "The file contains no records.", 0
    kind = _detect_kind(records)
    if kind is None:
        return False, "Could not find a StudentId or BookId field in the file.", 0

    if kind == "user":
        success, skipped = _import_users(records)
    else:
        success, skipped = _import_books(records)
    log_operation("IMPORT", None, f"{path}: {kind} imported={success} skipped={skipped}")
    message = f"Imported {success} {kind} record(s); {skipped} skipped (details in logs/system.log)."
    return success > 0, message, success
