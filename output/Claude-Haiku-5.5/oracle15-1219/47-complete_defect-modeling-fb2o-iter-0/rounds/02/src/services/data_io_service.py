"""Batch import and export of user and book data (CSV and JSON)."""
import csv
import datetime
import json
import os
import re

from config.settings import FILE_PATHS
from services.book_service import book_service
from services.user_service import user_service
from utils.logger import log_error, log_operation
from utils.validators import validator

_MD5_RE = re.compile(r"^[0-9a-fA-F]{32}$")


def _normalize_key(key):
    return re.sub(r"[^a-z]", "", str(key).lower())


def _get(record, *aliases):
    """Read a field from a record, matching keys case-insensitively and ignoring underscores."""
    lookup = {_normalize_key(k): v for k, v in record.items() if k is not None}
    for alias in aliases:
        value = lookup.get(_normalize_key(alias))
        if value is not None:
            return str(value).strip()
    return ""


def _truthy(text):
    return str(text).strip().lower() in ("1", "true", "yes", "y", "admin")


class DataIOService:
    """Exports users to CSV, books to JSON, and imports either format."""

    def _default_path(self, name, extension):
        stamp = datetime.datetime.now().strftime("%Y%m%d_%H%M%S")
        return os.path.join(FILE_PATHS["export_dir"], f"{name}_{stamp}.{extension}")

    def export_users_csv(self, path=None):
        """Export user data to CSV. Returns the file path, or None on failure."""
        target = (path or "").strip().strip('"') or self._default_path("users", "csv")
        try:
            os.makedirs(os.path.dirname(os.path.abspath(target)), exist_ok=True)
            users = user_service.get_all_users()
            with open(target, "w", newline="", encoding="utf-8-sig") as handle:
                writer = csv.writer(handle)
                writer.writerow(["StudentId", "Name", "Password", "IsAdmin", "tel", "CreateTime"])
                for user in users:
                    writer.writerow([user.student_id, user.name, user.password, user.is_admin,
                                     user.tel or "", user.create_time or ""])
        except (FileNotFoundError, PermissionError, OSError) as exc:
            log_error("export_users_csv", str(exc))
            return None
        log_operation("export_users", None, f"{len(users)} users exported to {target}")
        return target

    def export_books_json(self, path=None):
        """Export book data to JSON. Returns the file path, or None on failure."""
        target = (path or "").strip().strip('"') or self._default_path("books", "json")
        try:
            os.makedirs(os.path.dirname(os.path.abspath(target)), exist_ok=True)
            books = book_service.get_all_books()
            data = [
                {
                    "book_name": b.book_name,
                    "book_id": b.book_id,
                    "auth": b.auth,
                    "category": b.category,
                    "publisher": b.publisher,
                    "publish_time": b.publish_time,
                    "num_storage": b.num_storage,
                }
                for b in books
            ]
            with open(target, "w", encoding="utf-8") as handle:
                json.dump(data, handle, ensure_ascii=False, indent=2)
        except (FileNotFoundError, PermissionError, OSError, TypeError, ValueError) as exc:
            log_error("export_books_json", str(exc))
            return None
        log_operation("export_books", None, f"{len(data)} books exported to {target}")
        return target

    def _read_records(self, path, kind):
        target = (path or "").strip().strip('"')
        if not os.path.isfile(target):
            raise FileNotFoundError(target)
        extension = os.path.splitext(target)[1].lower()
        if extension == ".json":
            with open(target, "r", encoding="utf-8-sig") as handle:
                data = json.load(handle)
            if isinstance(data, dict):
                data = data.get(kind)
            if not isinstance(data, list):
                raise ValueError(f"JSON file must contain a list of {kind} records.")
            return [record for record in data if isinstance(record, dict)]
        if extension == ".csv":
            with open(target, "r", newline="", encoding="utf-8-sig") as handle:
                return [dict(row) for row in csv.DictReader(handle)]
        raise ValueError("Unsupported file format. Please use a .json or .csv file.")

    def import_users(self, path):
        """Import users from JSON or CSV. Passwords that are already MD5 digests are stored as-is."""
        try:
            records = self._read_records(path, "users")
        except FileNotFoundError:
            return False, "File not found. Please check the path."
        except PermissionError:
            return False, "Permission denied while reading the file."
        except (json.JSONDecodeError, ValueError, UnicodeDecodeError) as exc:
            return False, f"Invalid file content: {exc}"
        except OSError as exc:
            return False, f"Unable to read the file: {exc}"

        if not records:
            return False, "No user records were found in the file."

        imported = 0
        errors = []
        for index, record in enumerate(records, start=1):
            sid = _get(record, "student_id", "studentid", "id")
            name = _get(record, "name")
            password = _get(record, "password", "pwd")
            is_admin = 1 if _truthy(_get(record, "is_admin", "isadmin", "admin")) else 0
            tel = _get(record, "tel", "contact", "phone") or None
            ok, msg = user_service.add_user(
                sid, name, password, is_admin=is_admin, tel=tel,
                password_is_hash=bool(_MD5_RE.match(password)),
            )
            if ok:
                imported += 1
            else:
                errors.append(f"record {index}: {msg}")
        return self._summary("users", imported, len(records), errors)

    def import_books(self, path):
        """Import books from JSON or CSV. Duplicate or invalid records are skipped."""
        try:
            records = self._read_records(path, "books")
        except FileNotFoundError:
            return False, "File not found. Please check the path."
        except PermissionError:
            return False, "Permission denied while reading the file."
        except (json.JSONDecodeError, ValueError, UnicodeDecodeError) as exc:
            return False, f"Invalid file content: {exc}"
        except OSError as exc:
            return False, f"Unable to read the file: {exc}"

        if not records:
            return False, "No book records were found in the file."

        imported = 0
        errors = []
        for index, record in enumerate(records, start=1):
            title = _get(record, "book_name", "bookname", "title")
            bid = _get(record, "book_id", "bookid", "isbn", "id")
            author = _get(record, "auth", "author")
            category = _get(record, "category") or None
            publisher = _get(record, "publisher") or None
            publish_time = _get(record, "publish_time", "publishtime", "publication_time") or None
            stock_text = _get(record, "num_storage", "numstorage", "stock", "quantity") or "0"
            stock = validator.parse_int(stock_text)
            if stock is None:
                errors.append(f"record {index}: stock quantity must be a non-negative integer.")
                continue
            ok, msg = book_service.add_book(title, bid, author, category, publisher, publish_time, stock)
            if ok:
                imported += 1
            else:
                errors.append(f"record {index}: {msg}")
        return self._summary("books", imported, len(records), errors)

    @staticmethod
    def _summary(kind, imported, total, errors):
        message = f"Imported {imported} of {total} {kind}."
        if errors:
            message += f" Skipped {len(errors)}. First issues: " + "; ".join(errors[:5])
        log_operation(f"import_{kind}", None, message)
        return imported > 0, message


data_io_service = DataIOService()
