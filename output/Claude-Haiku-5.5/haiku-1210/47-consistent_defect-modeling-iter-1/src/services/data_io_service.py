"""Import and export of user and book data (JSON and CSV)."""
import csv
import json
import os
import re
from datetime import datetime

from config.settings import FILE_PATHS
from services.auth_service import auth_service
from services.book_service import book_service
from services.user_service import user_service
from utils.database import GENERIC_DB_MESSAGE, DatabaseError, db_manager
from utils.logger import log_error, log_operation

USER_EXPORT_FIELDS = ["StudentId", "Name", "IsAdmin", "tel", "CreateTime", "UpdateTime"]
BOOK_EXPORT_FIELDS = [
    "BookName", "BookId", "Auth", "Category", "Publisher", "PublishTime",
    "NumStorage", "NumCanBorrow", "NumBookinged",
]


def _operator():
    user = auth_service.current_user
    return user.student_id if user else "system"


def _default_path(prefix, extension):
    os.makedirs(FILE_PATHS["export_dir"], exist_ok=True)
    stamp = datetime.now().strftime("%Y%m%d_%H%M%S")
    return os.path.join(FILE_PATHS["export_dir"], f"{prefix}_{stamp}.{extension}")


def _file_error(exc, path):
    if isinstance(exc, FileNotFoundError):
        return f"File not found: {path}"
    if isinstance(exc, PermissionError):
        return f"Permission denied: {path}"
    return f"File operation failed: {type(exc).__name__}"


def _normalize_record(record):
    result = {}
    for key, value in record.items():
        if key is None:
            continue
        normalized = re.sub(r"[\s_\-]", "", str(key)).lower()
        result[normalized] = value.strip() if isinstance(value, str) else value
    return result


def _load_records(path):
    extension = os.path.splitext(path)[1].lower()
    if extension == ".json":
        with open(path, "r", encoding="utf-8") as handle:
            data = json.load(handle)
        if isinstance(data, dict):
            for key in ("users", "books", "records", "data"):
                if key in data:
                    data = data[key]
                    break
        if not isinstance(data, list):
            raise ValueError("JSON file must contain a list of records.")
        return [_normalize_record(item) for item in data if isinstance(item, dict)]
    if extension == ".csv":
        with open(path, "r", newline="", encoding="utf-8-sig") as handle:
            return [_normalize_record(row) for row in csv.DictReader(handle)]
    raise ValueError("Unsupported file type. Use .json or .csv.")


def _summary(kind, added, skipped):
    text = f"Imported {added} {kind}; skipped {len(skipped)}."
    if skipped:
        text += "\n  " + "\n  ".join(skipped[:5])
        if len(skipped) > 5:
            text += f"\n  ... and {len(skipped) - 5} more."
    return text


class DataIOService:
    def export_users_csv(self, path=None):
        """Export users to CSV (password hashes are excluded). Returns (bool, str)."""
        target = path or _default_path("users", "csv")
        try:
            users = db_manager.execute_query(
                "SELECT StudentId, Name, IsAdmin, tel, CreateTime, UpdateTime FROM user ORDER BY StudentId"
            )
            with open(target, "w", newline="", encoding="utf-8-sig") as handle:
                writer = csv.DictWriter(handle, fieldnames=USER_EXPORT_FIELDS)
                writer.writeheader()
                writer.writerows(users)
        except DatabaseError:
            return False, GENERIC_DB_MESSAGE
        except (OSError, csv.Error) as exc:
            return False, _file_error(exc, target)
        log_operation("EXPORT", _operator(), f"Exported {len(users)} users to {target}")
        return True, f"Exported {len(users)} users to {target}"

    def export_books_json(self, path=None):
        """Export books to JSON. Returns (bool, str)."""
        target = path or _default_path("books", "json")
        try:
            books = db_manager.execute_query(
                "SELECT BookName, BookId, Auth, Category, Publisher, PublishTime, "
                "NumStorage, NumCanBorrow, NumBookinged FROM book ORDER BY BookId"
            )
            with open(target, "w", encoding="utf-8") as handle:
                json.dump(books, handle, ensure_ascii=False, indent=2, default=str)
        except DatabaseError:
            return False, GENERIC_DB_MESSAGE
        except (OSError, TypeError, ValueError) as exc:
            return False, _file_error(exc, target)
        log_operation("EXPORT", _operator(), f"Exported {len(books)} books to {target}")
        return True, f"Exported {len(books)} books to {target}"

    def import_users(self, path):
        """Import users from JSON or CSV. Passwords in the file must be plaintext."""
        try:
            records = _load_records(path)
        except OSError as exc:
            return False, _file_error(exc, path)
        except (ValueError, csv.Error) as exc:
            return False, f"Could not read file: {exc}"
        if not records:
            return False, "No records were found in the file."

        added, skipped = 0, []
        for index, rec in enumerate(records, start=1):
            sid = str(rec.get("studentid") or "").strip()
            ok, msg = user_service.register_user(
                sid,
                str(rec.get("name") or ""),
                str(rec.get("password") or ""),
                str(rec.get("tel") or "") or None,
            )
            if not ok:
                skipped.append(f"record {index} ({sid or 'no ID'}): {msg}")
                continue
            if str(rec.get("isadmin") or "0").strip().lower() in ("1", "true", "yes", "y"):
                user_service.set_admin_flag(sid, True)
            added += 1
        log_operation("IMPORT", _operator(), f"Imported {added} users from {path}")
        return True, _summary("user(s)", added, skipped)

    def import_books(self, path):
        """Import books from JSON or CSV using the same rules as manual entry."""
        try:
            records = _load_records(path)
        except OSError as exc:
            return False, _file_error(exc, path)
        except (ValueError, csv.Error) as exc:
            return False, f"Could not read file: {exc}"
        if not records:
            return False, "No records were found in the file."

        added, skipped = 0, []
        for index, rec in enumerate(records, start=1):
            ok, msg = book_service.add_book(
                str(rec.get("bookname") or ""),
                str(rec.get("bookid") or ""),
                str(rec.get("auth") or ""),
                str(rec.get("category") or "") or None,
                str(rec.get("publisher") or "") or None,
                str(rec.get("publishtime") or "") or None,
                rec.get("numstorage") or 0,
            )
            if not ok:
                skipped.append(f"record {index} ({rec.get('bookid') or 'no ID'}): {msg}")
                continue
            added += 1
        log_operation("IMPORT", _operator(), f"Imported {added} books from {path}")
        return True, _summary("book(s)", added, skipped)


data_io_service = DataIOService()
