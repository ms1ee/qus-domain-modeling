"""Import and export of user and book data in JSON and CSV formats."""

import csv
import json
import os

from services.book_service import book_service
from services.user_service import user_service
from utils.logger import get_actor, log_error, log_operation

USER_EXPORT_FIELDS = ["StudentId", "Name", "IsAdmin", "tel"]
BOOK_EXPORT_FIELDS = [
    "BookName", "BookId", "Auth", "Category", "Publisher", "PublishTime",
    "NumStorage", "NumCanBorrow", "NumBookinged",
]


class ImportExportService:
    # ----- helpers ----------------------------------------------------------------
    @staticmethod
    def _write_records(path, records, fields):
        extension = os.path.splitext(path)[1].lower()
        directory = os.path.dirname(os.path.abspath(path))
        os.makedirs(directory, exist_ok=True)
        if extension == ".json":
            with open(path, "w", encoding="utf-8") as handle:
                json.dump(records, handle, ensure_ascii=False, indent=2)
        elif extension == ".csv":
            with open(path, "w", encoding="utf-8", newline="") as handle:
                writer = csv.DictWriter(handle, fieldnames=fields)
                writer.writeheader()
                writer.writerows(records)
        else:
            raise ValueError("Unsupported file format. Use .json or .csv.")

    @staticmethod
    def _read_records(path):
        extension = os.path.splitext(path)[1].lower()
        with open(path, "r", encoding="utf-8-sig", newline="") as handle:
            if extension == ".json":
                data = json.load(handle)
                if isinstance(data, dict):
                    for key in ("users", "books", "records", "data"):
                        if isinstance(data.get(key), list):
                            data = data[key]
                            break
                    else:
                        raise ValueError("The JSON object does not contain a list of records.")
                if not isinstance(data, list):
                    raise ValueError("The JSON file must contain a list of records.")
                return [dict(item) for item in data if isinstance(item, dict)]
            if extension == ".csv":
                return [dict(row) for row in csv.DictReader(handle)]
        raise ValueError("Unsupported file format. Use .json or .csv.")

    @staticmethod
    def _normalize(record):
        normalized = {}
        for key, value in record.items():
            if key is None:
                continue
            clean_key = str(key).lower().replace("_", "").replace(" ", "")
            normalized[clean_key] = "" if value is None else str(value).strip()
        return normalized

    @staticmethod
    def _summarize(label, success, errors, total):
        message = f"{label} finished: {success} of {total} record(s) imported successfully."
        if errors:
            message += " Problems: " + " | ".join(errors[:5])
            if len(errors) > 5:
                message += f" (and {len(errors) - 5} more)"
        return success > 0 or total == 0, message

    # ----- export -----------------------------------------------------------------
    def export_users(self, path):
        """Export users (password hashes are never exported). Format follows the file extension."""
        records = []
        try:
            for user in user_service.get_all_users():
                records.append({
                    "StudentId": user.student_id,
                    "Name": user.name,
                    "IsAdmin": int(user.is_admin),
                    "tel": user.tel or "",
                })
            self._write_records(path, records, USER_EXPORT_FIELDS)
        except (OSError, ValueError, TypeError) as exc:
            log_error("export_users", str(exc))
            return False
        log_operation("export_users", get_actor(), f"file={path}, count={len(records)}")
        return True

    def export_books(self, path):
        """Export book records. Format follows the file extension."""
        records = []
        try:
            for book in book_service.get_all_books():
                records.append({
                    "BookName": book.book_name,
                    "BookId": book.book_id,
                    "Auth": book.auth,
                    "Category": book.category or "",
                    "Publisher": book.publisher or "",
                    "PublishTime": book.publish_time or "",
                    "NumStorage": book.num_storage,
                    "NumCanBorrow": book.num_can_borrow,
                    "NumBookinged": book.num_booked,
                })
            self._write_records(path, records, BOOK_EXPORT_FIELDS)
        except (OSError, ValueError, TypeError) as exc:
            log_error("export_books", str(exc))
            return False
        log_operation("export_books", get_actor(), f"file={path}, count={len(records)}")
        return True

    # ----- import -----------------------------------------------------------------
    def import_books(self, path):
        """Import books from JSON or CSV. Returns (success, message)."""
        try:
            records = self._read_records(path)
        except (OSError, ValueError) as exc:
            log_error("import_books", str(exc))
            return False, "Could not read the file. Check that it exists and is valid JSON or CSV."
        success, errors = 0, []
        for index, record in enumerate(records, start=1):
            item = self._normalize(record)
            ok, message = book_service.add_book(
                item.get("bookname") or item.get("title") or item.get("name", ""),
                item.get("bookid") or item.get("id") or item.get("isbn", ""),
                item.get("auth") or item.get("author", ""),
                item.get("category") or None,
                item.get("publisher") or None,
                item.get("publishtime") or None,
                item.get("numstorage") or item.get("stock") or "0",
            )
            if ok:
                success += 1
            else:
                errors.append(f"Row {index}: {message}")
        log_operation("import_books", get_actor(), f"file={path}, success={success}, total={len(records)}")
        return self._summarize("Book import", success, errors, len(records))

    def import_users(self, path):
        """Import users from JSON or CSV. Plain-text passwords in the file are hashed on import."""
        try:
            records = self._read_records(path)
        except (OSError, ValueError) as exc:
            log_error("import_users", str(exc))
            return False, "Could not read the file. Check that it exists and is valid JSON or CSV."
        success, errors = 0, []
        for index, record in enumerate(records, start=1):
            item = self._normalize(record)
            is_admin = item.get("isadmin", "").lower() in ("1", "true", "yes", "y")
            ok, message = user_service.admin_create_user(
                item.get("studentid") or item.get("id", ""),
                item.get("name", ""),
                item.get("password", ""),
                item.get("tel") or None,
                is_admin,
            )
            if ok:
                success += 1
            else:
                errors.append(f"Row {index}: {message}")
        log_operation("import_users", get_actor(), f"file={path}, success={success}, total={len(records)}")
        return self._summarize("User import", success, errors, len(records))


import_export_service = ImportExportService()
