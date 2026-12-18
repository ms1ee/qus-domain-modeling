"""Import and export of user and book data in JSON and CSV formats."""
import csv
import json
import os
from datetime import datetime

from config.settings import FILE_PATHS
from services.auth_service import auth_service
from services.book_service import book_service
from services.user_service import user_service
from utils.logger import log_error, log_operation

BOOK_EXPORT_FIELDS = ["BookName", "BookId", "Auth", "Category", "Publisher", "PublishTime", "NumStorage"]
USER_EXPORT_FIELDS = ["StudentId", "Name", "IsAdmin", "tel", "CreateTime"]

BOOK_ALIASES = {
    "bookname": "BookName", "title": "BookName",
    "bookid": "BookId", "book_id": "BookId", "isbn": "BookId",
    "auth": "Auth", "author": "Auth",
    "category": "Category",
    "publisher": "Publisher",
    "publishtime": "PublishTime", "publish_time": "PublishTime",
    "numstorage": "NumStorage", "num_storage": "NumStorage", "stock": "NumStorage",
}

USER_ALIASES = {
    "studentid": "StudentId", "student_id": "StudentId",
    "name": "Name",
    "password": "Password",
    "tel": "tel", "contact": "tel",
}


def _normalize(record, aliases):
    fields = {}
    for key, value in record.items():
        if key is None:
            continue
        canonical = aliases.get(str(key).strip().lower())
        if canonical:
            fields[canonical] = "" if value is None else str(value).strip()
    return fields


def _timestamp():
    return datetime.now().strftime("%Y%m%d_%H%M%S")


def _actor():
    return auth_service.actor_id()


class DataIOService:
    # ----- export -----
    def export_users_csv(self, path=None):
        """Export user data (without password hashes) as CSV. Returns the path or None."""
        path = path or os.path.join(FILE_PATHS["export_dir"], f"users_{_timestamp()}.csv")
        users = user_service.get_all_users()
        try:
            os.makedirs(os.path.dirname(os.path.abspath(path)), exist_ok=True)
            with open(path, "w", newline="", encoding="utf-8-sig") as handle:
                writer = csv.DictWriter(handle, fieldnames=USER_EXPORT_FIELDS, extrasaction="ignore")
                writer.writeheader()
                for user in users:
                    writer.writerow({key: ("" if user.get(key) is None else user.get(key))
                                     for key in USER_EXPORT_FIELDS})
        except OSError as exc:
            log_error("export_users", f"{path}: {exc}")
            return None
        log_operation("EXPORT", _actor(), f"Exported {len(users)} user(s) to {path}")
        return path

    def export_books_json(self, path=None):
        """Export book data as JSON. Returns the path or None."""
        path = path or os.path.join(FILE_PATHS["export_dir"], f"books_{_timestamp()}.json")
        books = book_service.get_all_books()
        records = [{key: book.get(key) for key in BOOK_EXPORT_FIELDS} for book in books]
        try:
            os.makedirs(os.path.dirname(os.path.abspath(path)), exist_ok=True)
            with open(path, "w", encoding="utf-8") as handle:
                json.dump(records, handle, ensure_ascii=False, indent=2)
        except OSError as exc:
            log_error("export_books", f"{path}: {exc}")
            return None
        log_operation("EXPORT", _actor(), f"Exported {len(records)} book(s) to {path}")
        return path

    # ----- import -----
    @staticmethod
    def _read_json(path):
        with open(path, "r", encoding="utf-8-sig") as handle:
            data = json.load(handle)
        if isinstance(data, dict):
            records = []
            for key in ("books", "users"):
                value = data.get(key, [])
                if not isinstance(value, list):
                    raise ValueError(f"'{key}' must be a list")
                records.extend(value)
            return records
        if isinstance(data, list):
            return data
        raise ValueError("JSON root must be a list or an object with 'books'/'users' lists")

    @staticmethod
    def _read_csv(path):
        with open(path, "r", newline="", encoding="utf-8-sig") as handle:
            return list(csv.DictReader(handle))

    def import_file(self, path):
        """Import books and/or users from a JSON or CSV file. Returns (bool, str)."""
        if not path or not os.path.isfile(path):
            return False, f"File not found: {path}"
        extension = os.path.splitext(path)[1].lower()
        try:
            if extension == ".json":
                records = self._read_json(path)
            elif extension == ".csv":
                records = self._read_csv(path)
            else:
                return False, "Unsupported file type. Please use a .json or .csv file."
        except PermissionError:
            return False, "Permission denied while reading the file."
        except (OSError, ValueError, csv.Error) as exc:
            log_error("import", f"{path}: {exc}")
            return False, f"Could not read the file: {exc}"

        books_added = 0
        users_added = 0
        problems = []
        for index, raw in enumerate(records, start=1):
            if not isinstance(raw, dict):
                problems.append(f"record {index}: not an object")
                continue
            book_fields = _normalize(raw, BOOK_ALIASES)
            user_fields = _normalize(raw, USER_ALIASES)
            if "BookId" in book_fields:
                ok, message = book_service.add_book(
                    book_fields.get("BookName", ""),
                    book_fields["BookId"],
                    book_fields.get("Auth", ""),
                    book_fields.get("Category") or None,
                    book_fields.get("Publisher") or None,
                    book_fields.get("PublishTime") or None,
                    book_fields.get("NumStorage") or 0)
                if ok:
                    books_added += 1
                else:
                    problems.append(f"record {index}: {message}")
            elif "StudentId" in user_fields:
                ok, message = user_service.register_user(
                    user_fields["StudentId"],
                    user_fields.get("Name", ""),
                    user_fields.get("Password", ""),
                    user_fields.get("tel") or None)
                if ok:
                    users_added += 1
                else:
                    problems.append(f"record {index}: {message}")
            else:
                problems.append(f"record {index}: no BookId or StudentId field")

        summary = (f"Import finished: {books_added} book(s) and {users_added} user(s) added, "
                   f"{len(problems)} record(s) skipped.")
        for problem in problems[:5]:
            summary += f"\n    - {problem}"
        if len(problems) > 5:
            summary += f"\n    ... and {len(problems) - 5} more"
        log_operation("IMPORT", _actor(), f"{path}: {books_added} books, {users_added} users, "
                                          f"{len(problems)} skipped")
        return True, summary


data_io_service = DataIOService()
