"""Import and export of users and books in JSON and CSV formats."""
import csv
import json
import os
from datetime import datetime

from config.settings import FILE_PATHS, ensure_directories
from services.book_service import book_service
from services.user_service import user_service
from utils.logger import log_error, log_operation
from utils.validators import clean_text

BOOK_FIELD_ALIASES = {
    "book_name": ("BookName", "book_name", "title"),
    "book_id": ("BookId", "book_id", "id", "isbn"),
    "auth": ("Auth", "author", "auth"),
    "category": ("Category", "category"),
    "publisher": ("Publisher", "publisher"),
    "publish_time": ("PublishTime", "publish_time", "publication_time"),
    "num_storage": ("NumStorage", "stock", "stock_quantity", "num_storage", "quantity"),
}

USER_FIELD_ALIASES = {
    "student_id": ("StudentId", "student_id", "id"),
    "name": ("Name", "name"),
    "password": ("Password", "password"),
    "tel": ("tel", "contact", "phone"),
    "is_admin": ("IsAdmin", "is_admin", "admin"),
}

USER_EXPORT_COLUMNS = ["StudentId", "Name", "IsAdmin", "tel", "CreateTime", "UpdateTime"]


def _normalise(key):
    return str(key).strip().lower().replace("_", "")


def _pick(record, aliases):
    lookup = {_normalise(k): v for k, v in record.items()}
    for alias in aliases:
        key = _normalise(alias)
        if key in lookup:
            return lookup[key]
    return None


def _truthy(value):
    if isinstance(value, bool):
        return value
    if isinstance(value, (int, float)):
        return value == 1
    return clean_text(value).lower() in ("1", "true", "yes", "y")


class DataIOService:
    # ----- helpers -------------------------------------------------------------
    @staticmethod
    def _target(path, prefix, extension):
        if path:
            folder = os.path.dirname(os.path.abspath(path))
            os.makedirs(folder, exist_ok=True)
            return path
        ensure_directories()
        stamp = datetime.now().strftime("%Y%m%d_%H%M%S")
        return os.path.join(FILE_PATHS["export_dir"], f"{prefix}_{stamp}.{extension}")

    @staticmethod
    def _read_records(path):
        extension = os.path.splitext(path)[1].lower()
        if extension == ".json":
            with open(path, "r", encoding="utf-8-sig") as handle:
                data = json.load(handle)
            if isinstance(data, dict):
                for key in ("books", "users", "records", "data"):
                    if isinstance(data.get(key), list):
                        data = data[key]
                        break
                else:
                    raise ValueError("JSON object must contain a list of records.")
            if not isinstance(data, list):
                raise ValueError("JSON content must be a list of records.")
            return [item for item in data if isinstance(item, dict)]
        if extension == ".csv":
            with open(path, "r", encoding="utf-8-sig", newline="") as handle:
                return list(csv.DictReader(handle))
        raise ValueError("Unsupported file type. Use a .json or .csv file.")

    def _load(self, path):
        try:
            return self._read_records(path), ""
        except FileNotFoundError:
            message = f"File not found: {path}"
        except PermissionError:
            message = f"Permission denied when reading: {path}"
        except (ValueError, UnicodeDecodeError, csv.Error) as exc:
            message = f"Cannot parse the file: {exc}"
        except OSError as exc:
            message = f"File error: {exc}"
        log_error("data_import", message)
        return None, message

    # ----- exports -------------------------------------------------------------
    def export_users_csv(self, path=None):
        try:
            target = self._target(path, "users", "csv")
            users = user_service.get_all_users()
            with open(target, "w", encoding="utf-8", newline="") as handle:
                writer = csv.DictWriter(handle, fieldnames=USER_EXPORT_COLUMNS, extrasaction="ignore")
                writer.writeheader()
                for user in users:
                    writer.writerow(user)
        except OSError as exc:
            log_error("export_users", str(exc))
            return False, f"Export failed: {exc}"
        log_operation("export_users", "system", f"{len(users)} users exported to {target}")
        return True, f"Exported {len(users)} users to {target} (passwords are not exported)."

    def export_books_json(self, path=None):
        try:
            target = self._target(path, "books", "json")
            books = book_service.get_all_books()
            with open(target, "w", encoding="utf-8") as handle:
                json.dump(books, handle, ensure_ascii=False, indent=2, default=str)
        except OSError as exc:
            log_error("export_books", str(exc))
            return False, f"Export failed: {exc}"
        log_operation("export_books", "system", f"{len(books)} books exported to {target}")
        return True, f"Exported {len(books)} books to {target}."

    # ----- imports -------------------------------------------------------------
    def import_books(self, path):
        records, error = self._load(path)
        if records is None:
            return False, error
        added = skipped = 0
        errors = []
        for index, record in enumerate(records, start=1):
            fields = {key: _pick(record, aliases) for key, aliases in BOOK_FIELD_ALIASES.items()}
            book_id = clean_text(fields["book_id"])
            if book_service.get_book_by_id(book_id) is not None:
                skipped += 1
                continue
            ok, msg = book_service.add_book(
                book_name=fields["book_name"],
                book_id=book_id,
                auth=fields["auth"],
                category=fields["category"],
                publisher=fields["publisher"],
                publish_time=fields["publish_time"],
                num_storage=fields["num_storage"],
            )
            if ok:
                added += 1
            else:
                errors.append(f"record {index}: {msg}")
        log_operation("import_books", "system",
                      f"file={path} added={added} skipped={skipped} failed={len(errors)}")
        summary = f"Import finished: {added} added, {skipped} skipped (duplicate IDs), {len(errors)} failed."
        if errors:
            summary += " First errors: " + "; ".join(errors[:3])
        return True, summary

    def import_users(self, path):
        records, error = self._load(path)
        if records is None:
            return False, error
        added = skipped = 0
        errors = []
        for index, record in enumerate(records, start=1):
            fields = {key: _pick(record, aliases) for key, aliases in USER_FIELD_ALIASES.items()}
            sid = clean_text(fields["student_id"])
            if user_service.get_user_by_id(sid) is not None:
                skipped += 1
                continue
            ok, msg = user_service.register_user(
                sid,
                fields["name"],
                clean_text(fields["password"]),
                tel=clean_text(fields["tel"]) or None,
                is_admin=_truthy(fields["is_admin"]),
            )
            if ok:
                added += 1
            else:
                errors.append(f"record {index}: {msg}")
        log_operation("import_users", "system",
                      f"file={path} added={added} skipped={skipped} failed={len(errors)}")
        summary = f"Import finished: {added} added, {skipped} skipped (existing IDs), {len(errors)} failed."
        if errors:
            summary += " First errors: " + "; ".join(errors[:3])
        return True, summary


data_io_service = DataIOService()
