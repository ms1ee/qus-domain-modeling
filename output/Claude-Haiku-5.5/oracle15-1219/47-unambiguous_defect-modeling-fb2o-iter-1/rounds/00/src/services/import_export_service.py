"""Import and export of user and book data in JSON and CSV formats."""
import csv
import json
import os
from datetime import datetime

from config.settings import DEFAULT_IMPORT_PASSWORD, FILE_PATHS, ensure_directories
from services.book_service import book_service
from services.user_service import user_service
from utils.logger import log_error, log_operation


def _pick(record, *names):
    for name in names:
        value = record.get(name)
        if value is not None and str(value).strip() != "":
            return str(value).strip()
    return ""


class ImportExportService:
    def _export_path(self, prefix, extension, path):
        ensure_directories()
        if path:
            return path
        stamp = datetime.now().strftime("%Y%m%d_%H%M%S")
        return os.path.join(FILE_PATHS["export_dir"], f"{prefix}_{stamp}.{extension}")

    def export_users_csv(self, path=None):
        """Export users to CSV (passwords are never exported). Returns the path or None."""
        try:
            target = self._export_path("users", "csv", path)
            users = user_service.get_all_users()
            with open(target, "w", newline="", encoding="utf-8-sig") as handle:
                writer = csv.writer(handle)
                writer.writerow(["StudentId", "Name", "IsAdmin", "Tel", "CreateTime"])
                for user in users:
                    writer.writerow([user.student_id, user.name, int(user.is_admin),
                                     user.tel or "", user.create_time or ""])
            log_operation("EXPORT_USERS", None, f"path={target} count={len(users)}")
            return target
        except OSError as exc:
            log_error("export_users", str(exc))
            print(f"Export failed: {exc}")
            return None

    def export_books_json(self, path=None):
        """Export books to JSON. Returns the path or None."""
        try:
            target = self._export_path("books", "json", path)
            books = book_service.get_all_books()
            data = [
                {
                    "BookName": b.book_name,
                    "BookId": b.book_id,
                    "Auth": b.author,
                    "Category": b.category,
                    "Publisher": b.publisher,
                    "PublishTime": b.publish_time,
                    "NumStorage": b.num_storage,
                    "NumCanBorrow": b.num_can_borrow,
                    "NumBookinged": b.num_booking,
                }
                for b in books
            ]
            with open(target, "w", encoding="utf-8") as handle:
                json.dump(data, handle, ensure_ascii=False, indent=2)
            log_operation("EXPORT_BOOKS", None, f"path={target} count={len(data)}")
            return target
        except OSError as exc:
            log_error("export_books", str(exc))
            print(f"Export failed: {exc}")
            return None

    def _load_records(self, path):
        """Return (records, error_message). records is None on failure."""
        if not path or not os.path.isfile(path):
            return None, "File not found."
        extension = os.path.splitext(path)[1].lower()
        try:
            if extension == ".json":
                with open(path, encoding="utf-8-sig") as handle:
                    data = json.load(handle)
                if isinstance(data, dict):
                    for key in ("users", "books", "records", "data"):
                        if isinstance(data.get(key), list):
                            data = data[key]
                            break
                if not isinstance(data, list):
                    return None, "JSON file must contain a list of records."
                return [r for r in data if isinstance(r, dict)], ""
            if extension == ".csv":
                with open(path, newline="", encoding="utf-8-sig") as handle:
                    return [dict(row) for row in csv.DictReader(handle)], ""
            return None, "Unsupported file type. Use .json or .csv."
        except FileNotFoundError:
            return None, "File not found."
        except PermissionError:
            return None, "Permission denied when reading the file."
        except (ValueError, csv.Error) as exc:
            return None, f"File could not be parsed: {exc}"
        except OSError as exc:
            return None, f"File error: {exc}"

    def import_users(self, path):
        records, error = self._load_records(path)
        if records is None:
            return False, error
        imported, failures = 0, []
        for index, record in enumerate(records, start=1):
            student_id = _pick(record, "StudentId", "studentId", "student_id", "id")
            name = _pick(record, "Name", "name")
            password = _pick(record, "Password", "password") or DEFAULT_IMPORT_PASSWORD
            tel = _pick(record, "Tel", "tel", "contact")
            is_admin = _pick(record, "IsAdmin", "isAdmin", "is_admin").lower() in ("1", "true", "yes", "y")
            ok, message = user_service.register_user(student_id, name, password, tel or None)
            if ok and is_admin:
                user_service.set_user_role(student_id, True)
            if ok:
                imported += 1
            else:
                failures.append(f"record {index} ({student_id or 'no ID'}): {message}")
        log_operation("IMPORT_USERS", None, f"path={path} imported={imported} failed={len(failures)}")
        return True, self._summary("users", imported, failures)

    def import_books(self, path):
        records, error = self._load_records(path)
        if records is None:
            return False, error
        imported, failures = 0, []
        for index, record in enumerate(records, start=1):
            book_id = _pick(record, "BookId", "book_id", "bookId", "ISBN", "isbn", "id")
            title = _pick(record, "BookName", "book_name", "bookName", "title", "Title")
            author = _pick(record, "Auth", "auth", "Author", "author")
            category = _pick(record, "Category", "category") or None
            publisher = _pick(record, "Publisher", "publisher") or None
            publish_time = _pick(record, "PublishTime", "publish_time", "publishTime") or None
            stock_text = _pick(record, "NumStorage", "num_storage", "numStorage", "stock", "Stock") or "0"
            try:
                stock = int(float(stock_text))
            except ValueError:
                failures.append(f"record {index} ({book_id or 'no ID'}): invalid stock '{stock_text}'")
                continue
            ok, message = book_service.add_book(title, book_id, author, category,
                                                publisher, publish_time, stock)
            if ok:
                imported += 1
            else:
                failures.append(f"record {index} ({book_id or 'no ID'}): {message}")
        log_operation("IMPORT_BOOKS", None, f"path={path} imported={imported} failed={len(failures)}")
        return True, self._summary("books", imported, failures)

    @staticmethod
    def _summary(kind, imported, failures):
        text = f"Import finished: {imported} {kind} imported, {len(failures)} skipped."
        for line in failures[:5]:
            text += f"\n  - {line}"
        if len(failures) > 5:
            text += f"\n  ... and {len(failures) - 5} more."
        return text


import_export_service = ImportExportService()
