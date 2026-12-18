"""Import and export of user and book data in JSON and CSV formats."""

import csv
import json
import os

from services.book_service import book_service
from services.common import current_operator
from services.user_service import user_service
from utils.logger import log_error, log_operation

USER_EXPORT_FIELDS = ["student_id", "name", "tel", "is_admin"]
BOOK_EXPORT_FIELDS = [
    "book_id", "title", "author", "category", "publisher", "publish_time",
    "num_storage", "num_can_borrow", "num_booked",
]

# Maps normalised input keys (lower-case, no underscores/spaces) to canonical names.
ALIASES = {
    "studentid": "student_id",
    "name": "name",
    "password": "password",
    "tel": "tel",
    "contact": "tel",
    "isadmin": "is_admin",
    "bookid": "book_id",
    "bookname": "title",
    "title": "title",
    "auth": "author",
    "author": "author",
    "category": "category",
    "publisher": "publisher",
    "publishtime": "publish_time",
    "numstorage": "num_storage",
    "stock": "num_storage",
    "numcanborrow": "num_can_borrow",
    "numbookinged": "num_booked",
    "numbooked": "num_booked",
}


def _normalize_key(key):
    return str(key).replace("_", "").replace(" ", "").lower()


def _parse_flag(value):
    return 1 if str(value).strip().lower() in ("1", "true", "yes", "y", "admin") else 0


class DataIOService:
    def _format_of(self, path):
        ext = os.path.splitext(path)[1].lower()
        if ext == ".json":
            return "json"
        if ext == ".csv":
            return "csv"
        return None

    def _read_records(self, path):
        """Return (records, error). records is None when reading failed."""
        fmt = self._format_of(path)
        if fmt is None:
            return None, "Unsupported file type. Use a .json or .csv file."
        try:
            if fmt == "json":
                with open(path, "r", encoding="utf-8") as handle:
                    data = json.load(handle)
                if isinstance(data, dict):
                    data = next((value for value in data.values() if isinstance(value, list)), None)
                if not isinstance(data, list):
                    return None, "JSON file must contain a list of records."
                records = [dict(item) for item in data if isinstance(item, dict)]
            else:
                with open(path, "r", encoding="utf-8-sig", newline="") as handle:
                    records = [dict(row) for row in csv.DictReader(handle)]
            return records, ""
        except FileNotFoundError:
            return None, f"File not found: {path}"
        except PermissionError:
            return None, f"Permission denied while reading {path}."
        except json.JSONDecodeError as exc:
            return None, f"Invalid JSON format: {exc}"
        except (UnicodeDecodeError, csv.Error) as exc:
            return None, f"The file could not be parsed: {exc}"
        except OSError as exc:
            log_error("read_records", str(exc))
            return None, "The file could not be read."

    def _normalize_record(self, raw):
        result = {}
        for key, value in raw.items():
            canonical = ALIASES.get(_normalize_key(key))
            if canonical is None:
                continue
            if isinstance(value, str):
                value = value.strip()
            elif isinstance(value, float) and value.is_integer():
                value = int(value)
            result[canonical] = value
        return result

    def _write_records(self, path, fieldnames, records):
        fmt = self._format_of(path)
        if fmt is None:
            return False, "Unsupported file type. Use a .json or .csv file name."
        try:
            directory = os.path.dirname(os.path.abspath(path))
            os.makedirs(directory, exist_ok=True)
            if fmt == "json":
                with open(path, "w", encoding="utf-8") as handle:
                    json.dump(records, handle, ensure_ascii=False, indent=2)
            else:
                with open(path, "w", encoding="utf-8", newline="") as handle:
                    writer = csv.DictWriter(handle, fieldnames=fieldnames)
                    writer.writeheader()
                    writer.writerows(records)
            return True, f"Exported {len(records)} record(s) to {path}."
        except PermissionError:
            return False, f"Permission denied while writing {path}."
        except OSError as exc:
            log_error("write_records", str(exc))
            return False, "The file could not be written."

    # ----- export ---------------------------------------------------------------

    def export_users(self, path):
        """Export users (passwords are never exported)."""
        records = [
            {
                "student_id": user.student_id,
                "name": user.name,
                "tel": user.tel or "",
                "is_admin": user.is_admin,
            }
            for user in user_service.get_all_users()
        ]
        ok, message = self._write_records(path, USER_EXPORT_FIELDS, records)
        if ok:
            log_operation("export_users", current_operator(), f"Exported {len(records)} users to {path}")
        return ok, message

    def export_books(self, path):
        records = []
        for book in book_service.get_all_books():
            records.append({
                "book_id": book.book_id,
                "title": book.title,
                "author": book.author,
                "category": book.category or "",
                "publisher": book.publisher or "",
                "publish_time": book.publish_time or "",
                "num_storage": book.num_storage,
                "num_can_borrow": book.num_can_borrow,
                "num_booked": book.num_booked,
            })
        ok, message = self._write_records(path, BOOK_EXPORT_FIELDS, records)
        if ok:
            log_operation("export_books", current_operator(), f"Exported {len(records)} books to {path}")
        return ok, message

    # ----- import ---------------------------------------------------------------

    def import_users(self, path):
        """Import users from JSON or CSV. Passwords in the file are plain text and get hashed."""
        records, error = self._read_records(path)
        if records is None:
            return False, error
        created, skipped, problems = 0, 0, []
        for index, raw in enumerate(records, start=1):
            rec = self._normalize_record(raw)
            password = rec.get("password")
            if not password:
                skipped += 1
                problems.append(f"row {index}: missing password")
                continue
            ok, message = user_service.create_user(
                rec.get("student_id"), rec.get("name"), str(password),
                rec.get("tel") or None, _parse_flag(rec.get("is_admin", 0)),
            )
            if ok:
                created += 1
            else:
                skipped += 1
                problems.append(f"row {index}: {message}")
        summary = f"Imported {created} user(s); skipped {skipped}."
        if problems:
            summary += " Problems: " + "; ".join(problems[:3])
        log_operation("import_users", current_operator(), summary)
        return True, summary

    def import_books(self, path):
        records, error = self._read_records(path)
        if records is None:
            return False, error
        created, skipped, problems = 0, 0, []
        for index, raw in enumerate(records, start=1):
            rec = self._normalize_record(raw)
            fields, err = book_service.prepare_book_fields(
                rec.get("title"), rec.get("book_id"), rec.get("author"),
                rec.get("category"), rec.get("publisher"), rec.get("publish_time"),
                rec.get("num_storage", 0),
            )
            if fields is None:
                skipped += 1
                problems.append(f"row {index}: {err}")
                continue
            ok, message = book_service.insert_book_record(fields)
            if ok:
                created += 1
            else:
                skipped += 1
                problems.append(f"row {index}: {message}")
        summary = f"Imported {created} book(s); skipped {skipped}."
        if problems:
            summary += " Problems: " + "; ".join(problems[:3])
        log_operation("import_books", current_operator(), summary)
        return True, summary


data_io_service = DataIOService()
