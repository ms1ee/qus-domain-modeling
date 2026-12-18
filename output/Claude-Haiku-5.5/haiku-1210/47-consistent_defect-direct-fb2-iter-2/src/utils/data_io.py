"""Import and export of user and book data in JSON and CSV formats."""
import csv
import json
import os

from services.book_service import book_service
from services.session import current_operator_id
from services.user_service import user_service
from utils.database import DatabaseError, db_manager
from utils.logger import log_error, log_operation

USER_EXPORT_FIELDS = ["StudentId", "Name", "IsAdmin", "tel", "CreateTime"]
BOOK_EXPORT_FIELDS = [
    "BookName", "BookId", "Auth", "Category", "Publisher",
    "PublishTime", "NumStorage", "NumCanBorrow", "NumBookinged",
]


class DataIO:
    """Exports and imports users and books. Methods return (success, message)."""

    @staticmethod
    def _file_format(path):
        ext = os.path.splitext(path or "")[1].lower()
        return ext if ext in (".json", ".csv") else None

    def _write(self, path, records, fields):
        fmt = self._file_format(path)
        if fmt is None:
            return False, "Unsupported file type. Use a .json or .csv file name."
        try:
            os.makedirs(os.path.dirname(os.path.abspath(path)), exist_ok=True)
            if fmt == ".json":
                with open(path, "w", encoding="utf-8") as handle:
                    json.dump(records, handle, ensure_ascii=False, indent=2, default=str)
            else:
                with open(path, "w", newline="", encoding="utf-8-sig") as handle:
                    writer = csv.DictWriter(handle, fieldnames=fields, extrasaction="ignore")
                    writer.writeheader()
                    writer.writerows(records)
        except PermissionError:
            log_error("export_write", f"permission denied: {path}")
            return False, "Permission denied when writing the file."
        except OSError as exc:
            log_error("export_write", f"{path}: {exc}")
            return False, f"Could not write the file: {exc}"
        return True, f"Exported {len(records)} record(s) to {path}."

    def _read(self, path):
        """Return (records, error_message). records is None on failure."""
        fmt = self._file_format(path)
        if fmt is None:
            return None, "Unsupported file type. Use a .json or .csv file."
        try:
            if fmt == ".json":
                with open(path, "r", encoding="utf-8-sig") as handle:
                    data = json.load(handle)
                if isinstance(data, dict):
                    lists = [value for value in data.values() if isinstance(value, list)]
                    data = lists[0] if lists else []
                if not isinstance(data, list):
                    return None, "The JSON file must contain a list of records."
                raw_records = [item for item in data if isinstance(item, dict)]
            else:
                with open(path, "r", newline="", encoding="utf-8-sig") as handle:
                    raw_records = list(csv.DictReader(handle))
        except FileNotFoundError:
            return None, "File not found."
        except PermissionError:
            return None, "Permission denied when reading the file."
        except json.JSONDecodeError:
            return None, "The JSON file is malformed."
        except UnicodeDecodeError:
            return None, "The file encoding is not valid UTF-8."
        except OSError as exc:
            return None, f"File error: {exc}"
        records = []
        for item in raw_records:
            cleaned = {}
            for key, value in item.items():
                if key is None:
                    continue
                cleaned[str(key).strip()] = value.strip() if isinstance(value, str) else value
            records.append(cleaned)
        return records, ""

    # ----- export -----------------------------------------------------------------
    def export_users(self, path):
        """Export user accounts (password hashes are never exported)."""
        try:
            rows = db_manager.execute_query(
                "SELECT StudentId, Name, IsAdmin, tel, CreateTime FROM user ORDER BY StudentId"
            )
        except DatabaseError:
            return False, "Could not read user data from the database."
        ok, msg = self._write(path, rows, USER_EXPORT_FIELDS)
        if ok:
            log_operation("export_users", current_operator_id(), f"path={path}")
        return ok, msg

    def export_books(self, path):
        """Export all books."""
        try:
            rows = db_manager.execute_query(
                "SELECT BookName, BookId, Auth, Category, Publisher, PublishTime, "
                "NumStorage, NumCanBorrow, NumBookinged FROM book ORDER BY BookId"
            )
        except DatabaseError:
            return False, "Could not read book data from the database."
        ok, msg = self._write(path, rows, BOOK_EXPORT_FIELDS)
        if ok:
            log_operation("export_books", current_operator_id(), f"path={path}")
        return ok, msg

    # ----- import -----------------------------------------------------------------
    def import_users(self, path):
        """Import users. Each record needs StudentId, Name and a plain-text Password."""
        records, error = self._read(path)
        if records is None:
            return False, error
        added, skipped, problems = 0, 0, []
        for record in records:
            student_id = str(record.get("StudentId") or "").strip()
            ok, msg = user_service.register_user(
                student_id,
                str(record.get("Name") or ""),
                str(record.get("Password") or ""),
                str(record.get("tel") or "") or None,
            )
            if ok:
                added += 1
                if str(record.get("IsAdmin", "0")).strip() in ("1", "True", "true"):
                    user_service.set_admin(student_id, True)
            else:
                skipped += 1
                problems.append(f"{student_id or '?'}: {msg}")
        log_operation("import_users", current_operator_id(), f"path={path} added={added} skipped={skipped}")
        return True, self._summary(added, skipped, problems)

    def import_books(self, path):
        """Import books using the same validation as manual entry."""
        records, error = self._read(path)
        if records is None:
            return False, error
        added, skipped, problems = 0, 0, []
        for record in records:
            book_id = str(record.get("BookId") or "").strip()
            ok, msg = book_service.add_book(
                str(record.get("BookName") or ""),
                book_id,
                str(record.get("Auth") or ""),
                str(record.get("Category") or "") or None,
                str(record.get("Publisher") or "") or None,
                str(record.get("PublishTime") or "") or None,
                str(record.get("NumStorage") or "0"),
            )
            if ok:
                added += 1
            else:
                skipped += 1
                problems.append(f"{book_id or '?'}: {msg}")
        log_operation("import_books", current_operator_id(), f"path={path} added={added} skipped={skipped}")
        return True, self._summary(added, skipped, problems)

    @staticmethod
    def _summary(added, skipped, problems):
        lines = [f"Import finished: {added} added, {skipped} skipped."]
        for problem in problems[:10]:
            lines.append(f"  - {problem}")
        if len(problems) > 10:
            lines.append(f"  ... and {len(problems) - 10} more problem(s).")
        return "\n".join(lines)


data_io = DataIO()
