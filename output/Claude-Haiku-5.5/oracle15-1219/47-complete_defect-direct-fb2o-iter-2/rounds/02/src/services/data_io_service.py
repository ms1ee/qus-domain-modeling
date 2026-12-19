"""Batch import and export of users and books in JSON and CSV formats."""
import csv
import json
import os
import re
import time

from config.settings import EXPORT_DIR
from services.book_service import book_service
from services.user_service import user_service
from utils.logger import log_error, log_operation

BOOK_ALIASES = {
    "book_name": ["bookname", "title"],
    "book_id": ["bookid", "isbn", "id"],
    "auth": ["auth", "author"],
    "category": ["category"],
    "publisher": ["publisher"],
    "publish_time": ["publishtime", "publicationtime", "publishdate", "publicationdate"],
    "num_storage": ["numstorage", "stock", "quantity", "storage"],
}
USER_ALIASES = {
    "student_id": ["studentid", "studentno", "id"],
    "name": ["name", "username"],
    "password": ["password"],
    "tel": ["tel", "contact", "phone", "email"],
    "is_admin": ["isadmin", "role", "admin"],
}
USER_EXPORT_FIELDS = ["StudentId", "Name", "IsAdmin", "tel", "CreateTime"]


def _stamp():
    return time.strftime("%Y%m%d_%H%M%S")


def _normalize_key(key):
    return re.sub(r"[\s_\-]", "", str(key)).lower()


def _pick(record, aliases):
    for alias in aliases:
        if alias in record and record[alias] is not None:
            return record[alias]
    return None


class DataIOService:
    def _prepare(self, path):
        os.makedirs(os.path.dirname(os.path.abspath(path)), exist_ok=True)

    def export_users_csv(self, path=None):
        """Export user data (without password hashes) as CSV. Returns the file path or None."""
        target = path or os.path.join(EXPORT_DIR, f"users_{_stamp()}.csv")
        try:
            users = user_service.get_all_users()
            self._prepare(target)
            with open(target, "w", newline="", encoding="utf-8") as handle:
                writer = csv.DictWriter(handle, fieldnames=USER_EXPORT_FIELDS, extrasaction="ignore")
                writer.writeheader()
                for user in users:
                    writer.writerow(user)
            log_operation("export_users", "admin", f"{len(users)} users -> {target}")
            return target
        except (OSError, csv.Error) as exc:
            log_error("export_users", str(exc))
            print(f"Export failed: {exc}")
            return None

    def export_books_json(self, path=None):
        """Export book data as JSON. Returns the file path or None."""
        target = path or os.path.join(EXPORT_DIR, f"books_{_stamp()}.json")
        try:
            books = book_service.get_all_books()
            self._prepare(target)
            with open(target, "w", encoding="utf-8") as handle:
                json.dump(books, handle, ensure_ascii=False, indent=2, default=str)
            log_operation("export_books", "admin", f"{len(books)} books -> {target}")
            return target
        except (OSError, TypeError, ValueError) as exc:
            log_error("export_books", str(exc))
            print(f"Export failed: {exc}")
            return None

    def _load_records(self, path):
        extension = os.path.splitext(path)[1].lower()
        if extension == ".json":
            with open(path, encoding="utf-8-sig") as handle:
                data = json.load(handle)
            if isinstance(data, dict):
                for key in ("books", "users", "records", "data"):
                    if isinstance(data.get(key), list):
                        data = data[key]
                        break
                else:
                    raise ValueError("The JSON object does not contain a list of records.")
            if not isinstance(data, list):
                raise ValueError("The JSON file must contain a list of records.")
            return [
                {_normalize_key(k): v for k, v in item.items()}
                for item in data if isinstance(item, dict)
            ]
        if extension == ".csv":
            with open(path, newline="", encoding="utf-8-sig") as handle:
                reader = csv.DictReader(handle)
                return [
                    {_normalize_key(k): (v if v is not None else "") for k, v in row.items() if k}
                    for row in reader
                ]
        raise ValueError("Unsupported file type. Use a .json or .csv file.")

    def import_books(self, path):
        """Import books from a JSON or CSV file. Returns (success, summary)."""
        try:
            records = self._load_records(path)
        except FileNotFoundError:
            return False, f"File not found: {path}"
        except PermissionError:
            return False, f"Permission denied when reading: {path}"
        except (OSError, ValueError) as exc:
            log_error("import_books", str(exc))
            return False, f"Cannot read the file: {exc}"

        added, failures = 0, []
        for index, record in enumerate(records, 1):
            stock = _pick(record, BOOK_ALIASES["num_storage"])
            ok, message = book_service.add_book(
                book_name=_pick(record, BOOK_ALIASES["book_name"]) or "",
                book_id=_pick(record, BOOK_ALIASES["book_id"]) or "",
                auth=_pick(record, BOOK_ALIASES["auth"]) or "",
                category=_pick(record, BOOK_ALIASES["category"]) or None,
                publisher=_pick(record, BOOK_ALIASES["publisher"]) or None,
                publish_time=_pick(record, BOOK_ALIASES["publish_time"]) or None,
                num_storage=0 if stock in (None, "") else stock,
            )
            if ok:
                added += 1
            else:
                failures.append(f"record {index}: {message}")
        summary = f"Imported {added} book(s); {len(failures)} record(s) failed."
        for line in failures[:10]:
            summary += f"\n  - {line}"
        log_operation("import_books", "admin", f"{path} added={added} failed={len(failures)}")
        return len(failures) == 0, summary

    def import_users(self, path):
        """Import users from a JSON or CSV file. Passwords in the file are plain text.
        Returns (success, summary)."""
        try:
            records = self._load_records(path)
        except FileNotFoundError:
            return False, f"File not found: {path}"
        except PermissionError:
            return False, f"Permission denied when reading: {path}"
        except (OSError, ValueError) as exc:
            log_error("import_users", str(exc))
            return False, f"Cannot read the file: {exc}"

        added, failures = 0, []
        for index, record in enumerate(records, 1):
            sid = _pick(record, USER_ALIASES["student_id"]) or ""
            ok, message = user_service.register_user(
                student_id=str(sid),
                name=str(_pick(record, USER_ALIASES["name"]) or ""),
                password=str(_pick(record, USER_ALIASES["password"]) or ""),
                tel=str(_pick(record, USER_ALIASES["tel"]) or "") or None,
            )
            if ok:
                added += 1
                flag = str(_pick(record, USER_ALIASES["is_admin"]) or "").strip().lower()
                if flag in ("1", "true", "yes", "admin"):
                    user_service.set_user_role(str(sid), True)
            else:
                failures.append(f"record {index}: {message}")
        summary = f"Imported {added} user(s); {len(failures)} record(s) failed."
        for line in failures[:10]:
            summary += f"\n  - {line}"
        log_operation("import_users", "admin", f"{path} added={added} failed={len(failures)}")
        return len(failures) == 0, summary


data_io_service = DataIOService()
