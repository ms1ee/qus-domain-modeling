"""Batch import and export of users and books in JSON and CSV formats."""
import csv
import datetime
import json
import os

from config.settings import FILE_PATHS, ensure_directories
from services.book_service import book_service
from services.context import current_actor
from services.user_service import user_service
from utils.logger import log_error, log_operation

BOOK_FIELDS = {
    "book_name": ("book_name", "BookName", "title"),
    "book_id": ("book_id", "BookId", "id"),
    "auth": ("auth", "Auth", "author"),
    "category": ("category", "Category"),
    "publisher": ("publisher", "Publisher"),
    "publish_time": ("publish_time", "PublishTime", "publication_time"),
    "num_storage": ("num_storage", "NumStorage", "stock"),
}

USER_FIELDS = {
    "student_id": ("student_id", "StudentId"),
    "name": ("name", "Name"),
    "password": ("password", "Password"),
    "tel": ("tel", "Tel", "contact"),
    "is_admin": ("is_admin", "IsAdmin"),
}


def _pick(record, keys):
    for key in keys:
        if key in record and record[key] is not None:
            text = str(record[key]).strip()
            return text or None
    return None


def _default_path(prefix, extension):
    ensure_directories()
    stamp = datetime.datetime.now().strftime("%Y%m%d_%H%M%S")
    return os.path.join(FILE_PATHS["export_dir"], f"{prefix}_{stamp}.{extension}")


def _read_records(file_path):
    extension = os.path.splitext(file_path)[1].lower()
    if extension == ".json":
        with open(file_path, "r", encoding="utf-8-sig") as handle:
            data = json.load(handle)
        if isinstance(data, dict):
            for key in ("books", "users", "records", "data"):
                if isinstance(data.get(key), list):
                    data = data[key]
                    break
        if not isinstance(data, list):
            raise ValueError("The JSON file must contain a list of records.")
        return [record for record in data if isinstance(record, dict)]
    if extension == ".csv":
        with open(file_path, "r", newline="", encoding="utf-8-sig") as handle:
            reader = csv.DictReader(handle)
            return [{(key or "").strip(): value for key, value in row.items() if key} for row in reader]
    raise ValueError("Unsupported file type. Use a .json or .csv file.")


def _write_json(path, data):
    with open(path, "w", encoding="utf-8") as handle:
        json.dump(data, handle, ensure_ascii=False, indent=2)


def _write_csv(path, headers, rows):
    with open(path, "w", newline="", encoding="utf-8-sig") as handle:
        writer = csv.writer(handle)
        writer.writerow(headers)
        writer.writerows(rows)


def _summary(kind, added, errors, total):
    text = f"Imported {added} of {total} {kind} record(s)."
    if errors:
        text += " Errors: " + "; ".join(errors[:5])
        if len(errors) > 5:
            text += f" (and {len(errors) - 5} more)"
    return text


class DataIOService:
    """Import and export operations. Returns None or (False, message) on failure."""

    def export_users_csv(self, path=None):
        target = path or _default_path("users", "csv")
        try:
            users = user_service.get_all_users()
            rows = [[u.student_id, u.name, u.is_admin, u.tel or "", u.create_time or ""] for u in users]
            _write_csv(target, ["StudentId", "Name", "IsAdmin", "Tel", "CreateTime"], rows)
        except OSError as exc:
            log_error("export_users_csv", str(exc))
            return None
        log_operation("EXPORT_USERS", current_actor(), f"{len(rows)} users exported to {target}")
        return target

    def export_books_json(self, path=None):
        target = path or _default_path("books", "json")
        try:
            books = book_service.get_all_books()
            data = [
                {
                    "book_id": b.book_id,
                    "book_name": b.book_name,
                    "auth": b.author,
                    "category": b.category,
                    "publisher": b.publisher,
                    "publish_time": b.publish_time,
                    "num_storage": b.num_storage,
                    "num_can_borrow": b.num_can_borrow,
                    "num_booked": b.num_booked,
                }
                for b in books
            ]
            _write_json(target, data)
        except OSError as exc:
            log_error("export_books_json", str(exc))
            return None
        log_operation("EXPORT_BOOKS", current_actor(), f"{len(data)} books exported to {target}")
        return target

    def export_books_csv(self, path=None):
        target = path or _default_path("books", "csv")
        try:
            books = book_service.get_all_books()
            rows = [
                [b.book_id, b.book_name, b.author, b.category or "", b.publisher or "",
                 b.publish_time or "", b.num_storage, b.num_can_borrow, b.num_booked]
                for b in books
            ]
            _write_csv(
                target,
                ["BookId", "BookName", "Auth", "Category", "Publisher", "PublishTime",
                 "NumStorage", "NumCanBorrow", "NumBookinged"],
                rows,
            )
        except OSError as exc:
            log_error("export_books_csv", str(exc))
            return None
        log_operation("EXPORT_BOOKS", current_actor(), f"{len(rows)} books exported to {target}")
        return target

    def export_users_json(self, path=None):
        target = path or _default_path("users", "json")
        try:
            users = user_service.get_all_users()
            data = [
                {"student_id": u.student_id, "name": u.name, "is_admin": u.is_admin,
                 "tel": u.tel, "create_time": u.create_time}
                for u in users
            ]
            _write_json(target, data)
        except OSError as exc:
            log_error("export_users_json", str(exc))
            return None
        log_operation("EXPORT_USERS", current_actor(), f"{len(data)} users exported to {target}")
        return target

    def _read_or_error(self, file_path):
        try:
            return _read_records(file_path), None
        except FileNotFoundError:
            return None, f"File not found: {file_path}"
        except PermissionError:
            return None, "Permission denied when reading the file."
        except json.JSONDecodeError as exc:
            return None, f"Invalid JSON: {exc}"
        except UnicodeDecodeError:
            return None, "File encoding is not supported. Save the file as UTF-8."
        except (ValueError, csv.Error, OSError) as exc:
            return None, f"Could not read the file: {exc}"

    def import_books(self, file_path):
        records, error = self._read_or_error(file_path)
        if error:
            return False, error
        added = 0
        errors = []
        for index, record in enumerate(records, start=1):
            fields = {key: _pick(record, aliases) for key, aliases in BOOK_FIELDS.items()}
            ok, message = book_service.add_book(
                book_name=fields["book_name"] or "",
                book_id=fields["book_id"] or "",
                auth=fields["auth"] or "",
                category=fields["category"],
                publisher=fields["publisher"],
                publish_time=fields["publish_time"],
                num_storage=fields["num_storage"] or 0,
            )
            if ok:
                added += 1
            else:
                errors.append(f"record {index}: {message}")
        log_operation("IMPORT_BOOKS", current_actor(), f"{added} books imported from {file_path}")
        return True, _summary("book", added, errors, len(records))

    def import_users(self, file_path):
        records, error = self._read_or_error(file_path)
        if error:
            return False, error
        added = 0
        errors = []
        for index, record in enumerate(records, start=1):
            fields = {key: _pick(record, aliases) for key, aliases in USER_FIELDS.items()}
            ok, message = user_service.register_user(
                student_id=fields["student_id"] or "",
                name=fields["name"] or "",
                password=fields["password"] or "",
                tel=fields["tel"],
            )
            if ok:
                added += 1
                flag = (fields["is_admin"] or "0").lower()
                if flag in ("1", "true", "yes"):
                    user_service.set_admin_flag(fields["student_id"], 1)
            else:
                errors.append(f"record {index}: {message}")
        log_operation("IMPORT_USERS", current_actor(), f"{added} users imported from {file_path}")
        return True, _summary("user", added, errors, len(records))


data_io_service = DataIOService()
