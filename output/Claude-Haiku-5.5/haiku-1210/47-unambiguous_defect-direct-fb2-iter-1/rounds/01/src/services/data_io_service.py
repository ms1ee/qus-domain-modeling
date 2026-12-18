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
from utils.validators import validator


class DataIOService:
    """Exports user data (no password hashes) and book data; imports JSON or CSV files."""

    USER_EXPORT_FIELDS = ("StudentId", "Name", "IsAdmin", "tel", "CreateTime", "UpdateTime")
    BOOK_EXPORT_FIELDS = ("BookName", "BookId", "Auth", "Category", "Publisher", "PublishTime",
                          "NumStorage", "NumCanBorrow", "NumBookinged")
    USER_IMPORT_FIELDS = ("StudentId", "Name", "Password", "IsAdmin", "tel")
    BOOK_IMPORT_FIELDS = ("BookName", "BookId", "Auth", "Category", "Publisher", "PublishTime", "NumStorage")

    # ----- helpers -----
    @staticmethod
    def _export_file(prefix, fmt):
        directory = FILE_PATHS["export_dir"]
        os.makedirs(directory, exist_ok=True)
        stamp = datetime.datetime.now().strftime("%Y%m%d_%H%M%S")
        return os.path.join(directory, f"{prefix}_{stamp}.{fmt}")

    @staticmethod
    def _write(rows, fields, fmt, path):
        if fmt == "csv":
            with open(path, "w", newline="", encoding="utf-8") as handle:
                writer = csv.DictWriter(handle, fieldnames=list(fields), extrasaction="ignore")
                writer.writeheader()
                writer.writerows(rows)
        elif fmt == "json":
            with open(path, "w", encoding="utf-8") as handle:
                json.dump(rows, handle, ensure_ascii=False, indent=2)
        else:
            raise ValueError("Unsupported export format.")

    @staticmethod
    def _to_bool(value):
        if isinstance(value, bool):
            return value
        return validator.clean(value).lower() in ("1", "true", "yes", "y")

    def _read_records(self, path, root_key, fields):
        ext = os.path.splitext(path)[1].lower()
        with open(path, "r", encoding="utf-8-sig", newline="") as handle:
            if ext == ".json":
                data = json.load(handle)
                if isinstance(data, dict):
                    data = data.get(root_key)
                if not isinstance(data, list):
                    raise ValueError(f"JSON file must contain a list of records or a '{root_key}' list.")
                raw_records = data
            elif ext == ".csv":
                raw_records = list(csv.DictReader(handle))
            else:
                raise ValueError("Unsupported file type. Use a .json or .csv file.")
        lookup = {f.lower(): f for f in fields}
        records = []
        for raw in raw_records:
            if not isinstance(raw, dict):
                continue
            record = {}
            for key, value in raw.items():
                canonical = lookup.get(str(key).strip().lower().replace("_", "").replace(" ", ""))
                if canonical:
                    record[canonical] = value
            records.append(record)
        return records

    @staticmethod
    def _summary(kind, added, skipped):
        text = f"Import finished: {added} {kind} added, {len(skipped)} skipped."
        if skipped:
            text += " Reasons (first 5): " + " | ".join(skipped[:5])
        return text

    # ----- export -----
    def export_users(self, fmt="csv", path=None):
        """Export users (password hashes excluded). Returns the file path or None."""
        fmt = (fmt or "csv").lower()
        try:
            rows = [{k: u.get(k) for k in self.USER_EXPORT_FIELDS} for u in user_service.get_all_users()]
            target = path or self._export_file("users", fmt)
            self._write(rows, self.USER_EXPORT_FIELDS, fmt, target)
            log_operation("EXPORT", auth_service.actor_id(), f"users exported to {target}")
            return target
        except (OSError, ValueError, TypeError, csv.Error) as exc:
            log_error("export.users", str(exc))
            return None

    def export_books(self, fmt="json", path=None):
        """Export books. Returns the file path or None."""
        fmt = (fmt or "json").lower()
        try:
            rows = [{k: b.get(k) for k in self.BOOK_EXPORT_FIELDS} for b in book_service.get_all_books()]
            target = path or self._export_file("books", fmt)
            self._write(rows, self.BOOK_EXPORT_FIELDS, fmt, target)
            log_operation("EXPORT", auth_service.actor_id(), f"books exported to {target}")
            return target
        except (OSError, ValueError, TypeError, csv.Error) as exc:
            log_error("export.books", str(exc))
            return None

    # ----- import -----
    def import_users(self, path):
        """Import users from JSON or CSV. Passwords in the file are plain text and are hashed."""
        try:
            records = self._read_records(path, "users", self.USER_IMPORT_FIELDS)
        except FileNotFoundError:
            return False, f"File not found: {path}"
        except PermissionError:
            return False, "Permission denied while reading the file."
        except (OSError, ValueError, csv.Error) as exc:
            log_error("import.users", str(exc))
            return False, f"Invalid file: {exc}"
        if not records:
            return False, "No records were found in the file."
        actor = auth_service.actor_id()
        added, skipped = 0, []
        for index, rec in enumerate(records, start=1):
            ok, msg = user_service.admin_create_user(
                rec.get("StudentId"),
                rec.get("Name"),
                rec.get("Password"),
                rec.get("tel") or None,
                self._to_bool(rec.get("IsAdmin")),
                actor_id=actor,
            )
            if ok:
                added += 1
            else:
                skipped.append(f"record {index} ({rec.get('StudentId')}): {msg}")
        log_operation("IMPORT", actor, f"users imported from {path}: {added} added")
        return True, self._summary("user(s)", added, skipped)

    def import_books(self, path):
        """Import books from JSON or CSV. Duplicate book IDs are skipped."""
        try:
            records = self._read_records(path, "books", self.BOOK_IMPORT_FIELDS)
        except FileNotFoundError:
            return False, f"File not found: {path}"
        except PermissionError:
            return False, "Permission denied while reading the file."
        except (OSError, ValueError, csv.Error) as exc:
            log_error("import.books", str(exc))
            return False, f"Invalid file: {exc}"
        if not records:
            return False, "No records were found in the file."
        actor = auth_service.actor_id()
        added, skipped = 0, []
        for index, rec in enumerate(records, start=1):
            stock = rec.get("NumStorage")
            if stock in (None, ""):
                stock = 0
            ok, msg = book_service.add_book(
                rec.get("BookName"),
                rec.get("BookId"),
                rec.get("Auth"),
                rec.get("Category"),
                rec.get("Publisher"),
                rec.get("PublishTime"),
                stock,
            )
            if ok:
                added += 1
            else:
                skipped.append(f"record {index} ({rec.get('BookId')}): {msg}")
        log_operation("IMPORT", actor, f"books imported from {path}: {added} added")
        return True, self._summary("book(s)", added, skipped)
