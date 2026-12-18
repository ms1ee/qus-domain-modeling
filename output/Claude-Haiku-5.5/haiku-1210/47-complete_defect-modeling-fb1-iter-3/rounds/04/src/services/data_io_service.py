"""Import and export of user and book data in JSON and CSV formats."""
import csv
import json
import os
import re
from datetime import datetime

from config.settings import FILE_PATHS
from services.auth_service import auth_service
from services.book_service import book_service
from services.user_service import user_service
from utils.database import DatabaseError, db_manager
from utils.logger import log_error, log_operation

USER_EXPORT_COLUMNS = ["StudentId", "Name", "IsAdmin", "tel", "CreateTime"]
BOOK_EXPORT_COLUMNS = [
    "BookId", "BookName", "Auth", "Category", "Publisher", "PublishTime",
    "NumStorage", "NumCanBorrow", "NumBookinged",
]
BOOK_IMPORT_ALIASES = {
    "book_name": ("bookname", "title", "name"),
    "book_id": ("bookid", "isbn", "id"),
    "auth": ("auth", "author"),
    "category": ("category",),
    "publisher": ("publisher",),
    "publish_time": ("publishtime", "publicationtime", "publishdate"),
    "num_storage": ("numstorage", "stock", "quantity", "storage"),
}
DB_ERROR_MSG = "A database error occurred. Please try again later."


def _operator_id():
    user = auth_service.current_user
    return user.studentId if user else "system"


def _pick(record, keys):
    for key in keys:
        value = record.get(key)
        if value not in (None, ""):
            return value
    return None


class DataIOService:
    """Exports users (CSV/JSON) and books (JSON/CSV); imports users and books."""

    # ----- export ------------------------------------------------------------
    def _write_file(self, path, default_name, extension, writer):
        target = path or os.path.join(
            FILE_PATHS["export_dir"],
            f"{default_name}_{datetime.now().strftime('%Y%m%d_%H%M%S')}.{extension}",
        )
        try:
            os.makedirs(os.path.dirname(os.path.abspath(target)), exist_ok=True)
            with open(target, "w", encoding="utf-8", newline="") as handle:
                count = writer(handle)
        except PermissionError:
            return False, "Permission denied: the file could not be written."
        except FileNotFoundError:
            return False, "The target folder does not exist."
        except OSError as exc:
            log_error("EXPORT", f"{target}: {exc}")
            return False, "The file could not be written."
        log_operation("EXPORT", _operator_id(), f"{count} record(s) -> {target}")
        return True, f"Exported {count} record(s) to {target}."

    def _query(self, sql):
        try:
            return db_manager.execute_query(sql), ""
        except DatabaseError:
            return None, DB_ERROR_MSG

    def export_users_csv(self, path=None):
        rows, err = self._query(
            f"SELECT {', '.join(USER_EXPORT_COLUMNS)} FROM user ORDER BY StudentId"
        )
        if rows is None:
            return False, err

        def writer(handle):
            csv_writer = csv.DictWriter(handle, fieldnames=USER_EXPORT_COLUMNS)
            csv_writer.writeheader()
            csv_writer.writerows(rows)
            return len(rows)

        return self._write_file(path, "users_export", "csv", writer)

    def export_users_json(self, path=None):
        rows, err = self._query(
            f"SELECT {', '.join(USER_EXPORT_COLUMNS)} FROM user ORDER BY StudentId"
        )
        if rows is None:
            return False, err

        def writer(handle):
            json.dump(rows, handle, ensure_ascii=False, indent=2)
            return len(rows)

        return self._write_file(path, "users_export", "json", writer)

    def export_books_json(self, path=None):
        rows, err = self._query(
            f"SELECT {', '.join(BOOK_EXPORT_COLUMNS)} FROM book ORDER BY BookId"
        )
        if rows is None:
            return False, err

        def writer(handle):
            json.dump(rows, handle, ensure_ascii=False, indent=2)
            return len(rows)

        return self._write_file(path, "books_export", "json", writer)

    def export_books_csv(self, path=None):
        rows, err = self._query(
            f"SELECT {', '.join(BOOK_EXPORT_COLUMNS)} FROM book ORDER BY BookId"
        )
        if rows is None:
            return False, err

        def writer(handle):
            csv_writer = csv.DictWriter(handle, fieldnames=BOOK_EXPORT_COLUMNS)
            csv_writer.writeheader()
            csv_writer.writerows(rows)
            return len(rows)

        return self._write_file(path, "books_export", "csv", writer)

    # ----- import ------------------------------------------------------------
    @staticmethod
    def _normalize(record):
        normalized = {}
        for key, value in record.items():
            if key is None:
                continue
            clean_key = re.sub(r"[\s_\-]", "", str(key)).lower()
            normalized[clean_key] = None if value is None else str(value).strip()
        return normalized

    def _load_records(self, path, collection_key):
        """Read records from a JSON or CSV file. Returns (records, error_message)."""
        if not path:
            return None, "No file path was given."
        try:
            extension = os.path.splitext(path)[1].lower()
            with open(path, encoding="utf-8-sig", newline="") as handle:
                if extension == ".json":
                    data = json.load(handle)
                    if isinstance(data, dict):
                        data = data.get(collection_key, data.get("records"))
                    if not isinstance(data, list):
                        return None, "The JSON file must contain a list of records."
                    records = [item for item in data if isinstance(item, dict)]
                elif extension == ".csv":
                    records = list(csv.DictReader(handle))
                else:
                    return None, "Unsupported file type. Use a .json or .csv file."
        except FileNotFoundError:
            return None, f"File not found: {path}"
        except PermissionError:
            return None, "Permission denied while reading the file."
        except (ValueError, csv.Error):
            return None, "The file content is malformed and could not be parsed."
        except OSError:
            return None, "The file could not be read."
        return [self._normalize(record) for record in records], ""

    @staticmethod
    def _summary(label, created, failures):
        lines = [f"Imported {created} {label} record(s); {len(failures)} skipped."]
        lines.extend(failures[:10])
        if len(failures) > 10:
            lines.append(f"... and {len(failures) - 10} more.")
        return True, "\n".join(lines)

    def import_users(self, path):
        records, err = self._load_records(path, "users")
        if records is None:
            return False, err
        created, failures = 0, []
        for index, record in enumerate(records, start=1):
            sid = record.get("studentid") or ""
            ok, msg = user_service.register_user(
                sid,
                record.get("name") or "",
                record.get("password") or "",
                record.get("tel") or None,
            )
            if ok:
                created += 1
                if (record.get("isadmin") or "").lower() in ("1", "true", "yes", "y"):
                    user_service.set_admin_flag(sid, True)
            else:
                failures.append(f"row {index} ({sid or '?'}): {msg}")
        log_operation("IMPORT_USERS", _operator_id(), f"{created} created, {len(failures)} skipped")
        return self._summary("user", created, failures)

    def import_books(self, path):
        records, err = self._load_records(path, "books")
        if records is None:
            return False, err
        created, failures = 0, []
        for index, record in enumerate(records, start=1):
            fields = {
                target: _pick(record, aliases) for target, aliases in BOOK_IMPORT_ALIASES.items()
            }
            ok, msg = book_service.add_book(
                book_name=fields["book_name"] or "",
                book_id=fields["book_id"] or "",
                auth=fields["auth"] or "",
                category=fields["category"],
                publisher=fields["publisher"],
                publish_time=fields["publish_time"],
                num_storage=fields["num_storage"] or 0,
            )
            if ok:
                created += 1
            else:
                failures.append(f"row {index} ({fields['book_id'] or '?'}): {msg}")
        log_operation("IMPORT_BOOKS", _operator_id(), f"{created} created, {len(failures)} skipped")
        return self._summary("book", created, failures)


data_io_service = DataIOService()
