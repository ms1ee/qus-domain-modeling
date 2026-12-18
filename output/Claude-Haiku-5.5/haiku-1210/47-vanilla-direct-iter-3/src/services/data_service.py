"""Batch import and export of user and book data (JSON and CSV)."""
import csv
import json
import os
import re

from services.book_service import book_service
from services.user_service import user_service
from utils.logger import log_error, log_operation

BOOK_EXPORT_COLUMNS = ["BookName", "BookId", "Auth", "Category", "Publisher",
                       "PublishTime", "NumStorage", "NumCanBorrow", "NumBookinged"]
USER_EXPORT_COLUMNS = ["StudentId", "Name", "IsAdmin", "tel", "CreateTime", "UpdateTime"]


def _normalize_key(key):
    return re.sub(r"[\s_\-]", "", str(key)).lower()


class DataService:
    # ----- helpers --------------------------------------------------------------
    @staticmethod
    def _safe_write(path, writer):
        try:
            directory = os.path.dirname(os.path.abspath(path))
            os.makedirs(directory, exist_ok=True)
            with open(path, "w", encoding="utf-8", newline="") as fh:
                writer(fh)
            return True, f"Exported to {path}."
        except (OSError, ValueError, TypeError) as exc:
            log_error("EXPORT", str(exc))
            return False, f"Export failed: {exc.strerror if isinstance(exc, OSError) and exc.strerror else exc}"

    @staticmethod
    def _load_records(path):
        """Return (records, error_message). Records is None on failure."""
        extension = os.path.splitext(path)[1].lower()
        try:
            with open(path, "r", encoding="utf-8-sig", newline="") as fh:
                if extension == ".json":
                    data = json.load(fh)
                    if isinstance(data, dict):
                        for key in ("books", "users", "data", "records"):
                            if isinstance(data.get(key), list):
                                data = data[key]
                                break
                    if not isinstance(data, list):
                        return None, "JSON file must contain a list of records."
                    return data, ""
                if extension == ".csv":
                    return list(csv.DictReader(fh)), ""
                return None, "Unsupported file type. Use .json or .csv."
        except FileNotFoundError:
            return None, f"File not found: {path}"
        except PermissionError:
            return None, f"Permission denied: {path}"
        except (OSError, ValueError, csv.Error) as exc:
            log_error("IMPORT", str(exc))
            return None, "The file could not be parsed. Check its format."

    @staticmethod
    def _extract(record, *names):
        normalized = {_normalize_key(key): value for key, value in record.items()}
        for name in names:
            value = normalized.get(name)
            if value is None:
                continue
            text = str(value).strip()
            if text:
                return text
        return None

    # ----- exports --------------------------------------------------------------
    def export_users_csv(self, path):
        users = user_service.get_all_users()

        def writer(fh):
            dict_writer = csv.DictWriter(fh, fieldnames=USER_EXPORT_COLUMNS, extrasaction="ignore")
            dict_writer.writeheader()
            dict_writer.writerows(users)

        ok, message = self._safe_write(path, writer)
        if ok:
            log_operation("EXPORT_USERS", "system", f"{len(users)} users exported to {path}")
        return ok, message

    def export_books_json(self, path):
        books = book_service.get_all_books()

        def writer(fh):
            json.dump(books, fh, ensure_ascii=False, indent=2, default=str)

        ok, message = self._safe_write(path, writer)
        if ok:
            log_operation("EXPORT_BOOKS", "system", f"{len(books)} books exported to {path}")
        return ok, message

    def export_books_csv(self, path):
        books = book_service.get_all_books()

        def writer(fh):
            dict_writer = csv.DictWriter(fh, fieldnames=BOOK_EXPORT_COLUMNS, extrasaction="ignore")
            dict_writer.writeheader()
            dict_writer.writerows(books)

        ok, message = self._safe_write(path, writer)
        if ok:
            log_operation("EXPORT_BOOKS", "system", f"{len(books)} books exported to {path}")
        return ok, message

    # ----- imports --------------------------------------------------------------
    def import_books(self, path):
        """Import books from a JSON or CSV file. Returns (bool, str)."""
        records, error = self._load_records(path)
        if records is None:
            return False, error
        imported, skipped, problems = 0, 0, []
        for index, record in enumerate(records, start=1):
            if not isinstance(record, dict):
                skipped += 1
                problems.append(f"record {index}: not an object")
                continue
            ok, message = book_service.add_book(
                book_name=self._extract(record, "bookname", "title"),
                book_id=self._extract(record, "bookid", "id", "isbn"),
                auth=self._extract(record, "auth", "author"),
                category=self._extract(record, "category"),
                publisher=self._extract(record, "publisher"),
                publish_time=self._extract(record, "publishtime", "publishdate"),
                num_storage=self._extract(record, "numstorage", "stock", "quantity") or "0",
            )
            if ok:
                imported += 1
            else:
                skipped += 1
                problems.append(f"record {index}: {message}")
        summary = f"Import finished: {imported} imported, {skipped} skipped."
        if problems:
            summary += " First problems: " + "; ".join(problems[:5])
        log_operation("IMPORT_BOOKS", "system", summary)
        return True, summary

    def import_users(self, path):
        """Import regular users from a JSON or CSV file. Returns (bool, str)."""
        records, error = self._load_records(path)
        if records is None:
            return False, error
        imported, skipped, problems = 0, 0, []
        for index, record in enumerate(records, start=1):
            if not isinstance(record, dict):
                skipped += 1
                problems.append(f"record {index}: not an object")
                continue
            student_id = self._extract(record, "studentid", "id", "student")
            ok, message = user_service.register_user(
                student_id,
                self._extract(record, "name"),
                self._extract(record, "password"),
                self._extract(record, "tel", "contact", "phone"),
            )
            if ok:
                is_admin = (self._extract(record, "isadmin", "admin") or "0").lower() in ("1", "true", "yes", "y")
                if is_admin:
                    user_service.set_permission(student_id, True)
                imported += 1
            else:
                skipped += 1
                problems.append(f"record {index}: {message}")
        summary = f"Import finished: {imported} imported, {skipped} skipped."
        if problems:
            summary += " First problems: " + "; ".join(problems[:5])
        log_operation("IMPORT_USERS", "system", summary)
        return True, summary


data_service = DataService()
