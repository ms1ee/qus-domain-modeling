"""Import and export of user and book data in JSON and CSV formats."""
import csv
import json
import os
import re

from config.settings import FILE_PATHS, ensure_directories
from services.book_service import book_service
from services.user_service import user_service
from utils.logger import log_error, log_operation

USER_FIELDS = ["student_id", "name", "is_admin", "tel", "create_time"]
BOOK_FIELDS = ["book_name", "book_id", "author", "category", "publisher", "publish_time",
               "num_storage", "num_can_borrow", "num_bookinged"]


def _text(value):
    if value is None:
        return None
    text = str(value).strip()
    return text if text else None


class DataIOService:
    # ----- export ------------------------------------------------------------
    def _default_path(self, name):
        ensure_directories()
        return os.path.join(FILE_PATHS["export_dir"], name)

    def _write_file(self, path, writer_fn, operator="system"):
        try:
            os.makedirs(os.path.dirname(os.path.abspath(path)), exist_ok=True)
            with open(path, "w", newline="", encoding="utf-8-sig") as handle:
                writer_fn(handle)
            log_operation("DATA_EXPORT", operator, f"Exported data to {path}")
            return path
        except PermissionError:
            log_error("export", f"Permission denied: {path}")
            print(f"  [FAILED] Permission denied when writing {path}.")
        except OSError as exc:
            log_error("export", f"{path}: {exc}")
            print(f"  [FAILED] Could not write file: {exc}")
        return None

    def export_users_csv(self, file_path=None):
        """Export user data (without password hashes) as CSV. Returns the path or None."""
        path = file_path or self._default_path("users.csv")
        users = user_service.get_all_users()

        def write(handle):
            writer = csv.DictWriter(handle, fieldnames=USER_FIELDS, extrasaction="ignore")
            writer.writeheader()
            for user in users:
                writer.writerow(user.to_dict())

        return self._write_file(path, write)

    def export_books_json(self, file_path=None):
        """Export book data as JSON. Returns the path or None."""
        path = file_path or self._default_path("books.json")
        books = [b.to_dict() for b in book_service.get_all_books()]

        def write(handle):
            json.dump(books, handle, indent=2, ensure_ascii=False)

        return self._write_file(path, write)

    def export_books_csv(self, file_path=None):
        path = file_path or self._default_path("books.csv")
        books = [b.to_dict() for b in book_service.get_all_books()]

        def write(handle):
            writer = csv.DictWriter(handle, fieldnames=BOOK_FIELDS, extrasaction="ignore")
            writer.writeheader()
            for book in books:
                writer.writerow(book)

        return self._write_file(path, write)

    # ----- import ------------------------------------------------------------
    def _read_records(self, file_path):
        ext = os.path.splitext(file_path)[1].lower()
        with open(file_path, "r", encoding="utf-8-sig", newline="") as handle:
            if ext == ".json":
                data = json.load(handle)
                if isinstance(data, dict):
                    data = next((v for v in data.values() if isinstance(v, list)), [])
                if not isinstance(data, list):
                    raise ValueError("JSON file must contain a list of records.")
                return [dict(r) for r in data if isinstance(r, dict)]
            if ext == ".csv":
                return list(csv.DictReader(handle))
        raise ValueError("Unsupported file format. Use a .json or .csv file.")

    def _load_records(self, file_path):
        try:
            return self._read_records(file_path), None
        except FileNotFoundError:
            return None, f"File not found: {file_path}"
        except PermissionError:
            return None, "Permission denied when reading the file."
        except UnicodeDecodeError:
            return None, "The file encoding is not UTF-8."
        except (ValueError, OSError) as exc:
            log_error("import", f"{file_path}: {exc}")
            return None, f"Could not read the file: {exc}"

    def _normalize(self, record):
        return {re.sub(r"[^a-z0-9]", "", str(k).lower()): v for k, v in record.items() if k is not None}

    def _pick(self, norm, *aliases):
        for alias in aliases:
            value = norm.get(alias)
            if value is not None and str(value).strip() != "":
                return value
        return None

    def _summary(self, label, added, failures):
        message = f"{label} finished: {added} record(s) added, {len(failures)} skipped."
        if failures:
            message += " First problems: " + "; ".join(failures[:5])
        return message

    def import_books(self, file_path):
        records, error = self._load_records(file_path)
        if error:
            return False, error
        added, failures = 0, []
        for index, record in enumerate(records, start=1):
            norm = self._normalize(record)
            try:
                stock_raw = self._pick(norm, "numstorage", "stock", "quantity", "storage")
                stock = int(str(stock_raw).strip()) if stock_raw is not None else 0
            except ValueError:
                failures.append(f"Row {index}: stock quantity is not a whole number")
                continue
            ok, msg = book_service.add_book(
                book_name=_text(self._pick(norm, "bookname", "title")),
                book_id=_text(self._pick(norm, "bookid", "isbn", "id")),
                auth=_text(self._pick(norm, "auth", "author")),
                category=_text(self._pick(norm, "category")),
                publisher=_text(self._pick(norm, "publisher")),
                publish_time=_text(self._pick(norm, "publishtime", "publishdate", "publicationtime")),
                num_storage=stock,
            )
            if ok:
                added += 1
            else:
                failures.append(f"Row {index}: {msg}")
        return True, self._summary("Book import", added, failures)

    def import_users(self, file_path):
        records, error = self._load_records(file_path)
        if error:
            return False, error
        added, failures = 0, []
        for index, record in enumerate(records, start=1):
            norm = self._normalize(record)
            password = self._pick(norm, "password")
            ok, msg = user_service.register_user(
                _text(self._pick(norm, "studentid", "userid", "id")),
                _text(self._pick(norm, "name")),
                "" if password is None else str(password),
                _text(self._pick(norm, "tel", "contact", "phone", "email")),
            )
            if not ok:
                failures.append(f"Row {index}: {msg}")
                continue
            added += 1
            admin_flag = _text(self._pick(norm, "isadmin", "admin"))
            if admin_flag is not None and admin_flag.lower() in ("1", "true", "yes", "y"):
                sid = _text(self._pick(norm, "studentid", "userid", "id"))
                user_service.set_admin_flag(sid, True)
        return True, self._summary("User import", added, failures)


data_io_service = DataIOService()
