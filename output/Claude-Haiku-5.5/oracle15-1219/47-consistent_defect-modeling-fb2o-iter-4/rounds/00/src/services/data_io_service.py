"""Import and export of user and book data in JSON and CSV formats."""
import csv
import datetime
import json
import os

from config.settings import FILE_PATHS
from services.auth_service import auth_service
from services.book_service import book_service
from services.user_service import user_service
from utils.logger import log_error, log_operation

USER_EXPORT_FIELDS = ["StudentId", "Name", "IsAdmin", "tel", "CreateTime"]
BOOK_EXPORT_FIELDS = ["BookName", "BookId", "Auth", "Category", "Publisher", "PublishTime",
                      "NumStorage", "NumCanBorrow", "NumBookinged"]


def _export_path(name, extension):
    os.makedirs(FILE_PATHS["export_dir"], exist_ok=True)
    stamp = datetime.datetime.now().strftime("%Y%m%d_%H%M%S")
    return os.path.join(FILE_PATHS["export_dir"], f"{name}_{stamp}.{extension}")


def _pick(record, *keys):
    """Return the first non-empty value among the candidate keys, as stripped text."""
    for key in keys:
        if key in record and record[key] not in (None, ""):
            return str(record[key]).strip()
    return ""


class DataIOService:
    # ----- export ----------------------------------------------------------
    def export_users_csv(self, path=None):
        """Export user data (password hashes excluded). Returns file path or None."""
        target = None
        try:
            users = user_service.get_all_users()
            target = path or _export_path("users", "csv")
            os.makedirs(os.path.dirname(os.path.abspath(target)), exist_ok=True)
            with open(target, "w", newline="", encoding="utf-8-sig") as handle:
                writer = csv.DictWriter(handle, fieldnames=USER_EXPORT_FIELDS)
                writer.writeheader()
                for user in users:
                    writer.writerow({
                        "StudentId": user.studentId,
                        "Name": user.name,
                        "IsAdmin": user.isAdmin,
                        "tel": user.tel or "",
                        "CreateTime": user.createTime or "",
                    })
        except (OSError, csv.Error) as exc:
            log_error("EXPORT_USERS", str(exc))
            return None
        log_operation("EXPORT", auth_service.current_student_id(), f"users exported to {target}")
        return target

    def export_books_json(self, path=None):
        """Export book data as JSON. Returns file path or None."""
        target = None
        try:
            data = [{
                "bookName": b.bookName,
                "bookId": b.bookId,
                "author": b.author,
                "category": b.category or "",
                "publisher": b.publisher or "",
                "publishTime": b.publishTime or "",
                "numStorage": b.numStorage,
                "numCanBorrow": b.numCanBorrow,
                "numBookinged": b.numBookinged,
            } for b in book_service.get_all_books()]
            target = path or _export_path("books", "json")
            os.makedirs(os.path.dirname(os.path.abspath(target)), exist_ok=True)
            with open(target, "w", encoding="utf-8") as handle:
                json.dump(data, handle, ensure_ascii=False, indent=2)
        except (OSError, TypeError, ValueError) as exc:
            log_error("EXPORT_BOOKS", str(exc))
            return None
        log_operation("EXPORT", auth_service.current_student_id(), f"books exported to {target}")
        return target

    def export_books_csv(self, path=None):
        """Export book data as CSV. Returns file path or None."""
        target = None
        try:
            books = book_service.get_all_books()
            target = path or _export_path("books", "csv")
            os.makedirs(os.path.dirname(os.path.abspath(target)), exist_ok=True)
            with open(target, "w", newline="", encoding="utf-8-sig") as handle:
                writer = csv.DictWriter(handle, fieldnames=BOOK_EXPORT_FIELDS)
                writer.writeheader()
                for b in books:
                    writer.writerow({
                        "BookName": b.bookName,
                        "BookId": b.bookId,
                        "Auth": b.author,
                        "Category": b.category or "",
                        "Publisher": b.publisher or "",
                        "PublishTime": b.publishTime or "",
                        "NumStorage": b.numStorage,
                        "NumCanBorrow": b.numCanBorrow,
                        "NumBookinged": b.numBookinged,
                    })
        except (OSError, csv.Error) as exc:
            log_error("EXPORT_BOOKS", str(exc))
            return None
        log_operation("EXPORT", auth_service.current_student_id(), f"books exported to {target}")
        return target

    # ----- import ----------------------------------------------------------
    @staticmethod
    def _read_records(path):
        extension = os.path.splitext(path)[1].lower()
        if extension == ".json":
            with open(path, encoding="utf-8") as handle:
                data = json.load(handle)
            if isinstance(data, dict):
                found = None
                for key in ("users", "books", "records", "data"):
                    if isinstance(data.get(key), list):
                        found = data[key]
                        break
                if found is None:
                    raise ValueError("JSON object does not contain a list of records.")
                data = found
            if not isinstance(data, list):
                raise ValueError("JSON must contain a list of records.")
            return [record for record in data if isinstance(record, dict)]
        if extension == ".csv":
            with open(path, newline="", encoding="utf-8-sig") as handle:
                return list(csv.DictReader(handle))
        raise ValueError("Unsupported file format. Use a .json or .csv file.")

    def _read_or_report(self, path):
        try:
            return self._read_records(path), None
        except FileNotFoundError:
            return None, f"File not found: {path}"
        except PermissionError:
            return None, f"Permission denied when reading: {path}"
        except (OSError, ValueError, csv.Error) as exc:
            log_error("IMPORT", f"{path}: {exc}")
            return None, f"The file could not be read: {exc}"

    def import_books(self, path):
        """Import books from JSON or CSV. Returns (bool success, str summary)."""
        records, problem = self._read_or_report(path)
        if records is None:
            return False, problem
        imported, errors = 0, []
        for index, record in enumerate(records, start=1):
            ok, message = book_service.add_book(
                book_name=_pick(record, "BookName", "bookName", "book_name", "title"),
                book_id=_pick(record, "BookId", "bookId", "book_id"),
                auth=_pick(record, "Auth", "author", "auth"),
                category=_pick(record, "Category", "category") or None,
                publisher=_pick(record, "Publisher", "publisher") or None,
                publish_time=_pick(record, "PublishTime", "publishTime", "publish_time") or None,
                num_storage=_pick(record, "NumStorage", "numStorage", "num_storage", "stock") or "0",
            )
            if ok:
                imported += 1
            else:
                errors.append(f"record {index}: {message}")
        summary = f"Imported {imported} of {len(records)} book record(s)."
        if errors:
            summary += " Failed: " + "; ".join(errors[:5])
            if len(errors) > 5:
                summary += f" (and {len(errors) - 5} more)"
        log_operation("IMPORT", auth_service.current_student_id(), f"books from {path}: {imported} imported")
        return len(errors) == 0, summary

    def import_users(self, path):
        """Import users from JSON or CSV. Passwords are hashed on registration."""
        records, problem = self._read_or_report(path)
        if records is None:
            return False, problem
        operator = auth_service.current_student_id()
        imported, errors = 0, []
        for index, record in enumerate(records, start=1):
            sid = _pick(record, "StudentId", "studentId", "student_id")
            ok, message = user_service.register_user(
                sid,
                _pick(record, "Name", "name"),
                _pick(record, "Password", "password"),
                _pick(record, "tel", "Tel", "contact") or None,
            )
            if ok:
                imported += 1
                admin_flag = _pick(record, "IsAdmin", "isAdmin", "is_admin").lower()
                if admin_flag in ("1", "true", "yes"):
                    user_service.set_admin_flag(sid, True, operator=operator)
            else:
                errors.append(f"record {index} ({sid or 'no ID'}): {message}")
        summary = f"Imported {imported} of {len(records)} user record(s)."
        if errors:
            summary += " Failed: " + "; ".join(errors[:5])
            if len(errors) > 5:
                summary += f" (and {len(errors) - 5} more)"
        log_operation("IMPORT", operator, f"users from {path}: {imported} imported")
        return len(errors) == 0, summary


data_io_service = DataIOService()
