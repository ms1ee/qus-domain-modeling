"""Import and export of user and book data in JSON and CSV formats."""
import csv
import json
import os
from datetime import datetime

from config.settings import FILE_PATHS, ensure_directories
from services.book_service import book_service
from services.user_service import user_service
from utils.logger import log_error, log_operation

USER_EXPORT_FIELDS = ["StudentId", "Name", "IsAdmin", "tel", "CreateTime", "UpdateTime"]
BOOK_EXPORT_FIELDS = [
    "BookId", "BookName", "Auth", "Category", "Publisher", "PublishTime",
    "NumStorage", "NumCanBorrow", "NumBookinged",
]


class DataIOService:
    @staticmethod
    def _default_export_path(prefix, extension):
        ensure_directories()
        stamp = datetime.now().strftime("%Y%m%d_%H%M%S")
        return os.path.join(FILE_PATHS["export_dir"], f"{prefix}_{stamp}.{extension}")

    @staticmethod
    def _pick(row, *keys):
        """Fetch a value by one of several field names; matching ignores case, '_' and spaces."""
        normalized = {
            str(k).lower().replace("_", "").replace(" ", ""): v for k, v in row.items() if k is not None
        }
        for key in keys:
            norm = key.lower().replace("_", "").replace(" ", "")
            value = normalized.get(norm)
            if value is not None:
                return str(value).strip()
        return ""

    @staticmethod
    def _load_records(path):
        extension = os.path.splitext(path)[1].lower()
        if extension == ".json":
            with open(path, "r", encoding="utf-8") as handle:
                data = json.load(handle)
            if isinstance(data, dict):
                found = None
                for key in ("users", "books", "records", "data", "items"):
                    if isinstance(data.get(key), list):
                        found = data[key]
                        break
                if found is None:
                    raise ValueError("JSON object does not contain a list of records.")
                data = found
            if not isinstance(data, list):
                raise ValueError("JSON content must be a list of records.")
            return [item for item in data if isinstance(item, dict)]
        if extension == ".csv":
            with open(path, "r", encoding="utf-8-sig", newline="") as handle:
                return list(csv.DictReader(handle))
        raise ValueError("Unsupported file format. Use a .json or .csv file.")

    def export_users_csv(self, path=None):
        """Export user data (without passwords) as CSV. Returns (bool, str)."""
        target = path or self._default_export_path("users_export", "csv")
        try:
            users = user_service.get_all_users()
            ensure_directories()
            with open(target, "w", encoding="utf-8", newline="") as handle:
                writer = csv.DictWriter(handle, fieldnames=USER_EXPORT_FIELDS, extrasaction="ignore")
                writer.writeheader()
                for user in users:
                    writer.writerow(user)
        except (OSError, csv.Error) as exc:
            log_error("export_users_csv", str(exc))
            return False, f"User export failed: {exc}"
        log_operation("EXPORT_USERS", "admin", f"{len(users)} users -> {target}")
        return True, f"Exported {len(users)} user(s) to {target}."

    def export_books_json(self, path=None):
        """Export book data as JSON. Returns (bool, str)."""
        target = path or self._default_export_path("books_export", "json")
        try:
            books = book_service.list_books()
            payload = [{key: book.get(key) for key in BOOK_EXPORT_FIELDS} for book in books]
            ensure_directories()
            with open(target, "w", encoding="utf-8") as handle:
                json.dump(payload, handle, ensure_ascii=False, indent=2)
        except (OSError, TypeError, ValueError) as exc:
            log_error("export_books_json", str(exc))
            return False, f"Book export failed: {exc}"
        log_operation("EXPORT_BOOKS", "admin", f"{len(payload)} books -> {target}")
        return True, f"Exported {len(payload)} book(s) to {target}."

    def import_users(self, path):
        """Import users from a JSON or CSV file. Returns (bool, str)."""
        try:
            records = self._load_records(path)
        except (OSError, ValueError, UnicodeDecodeError, csv.Error) as exc:
            log_error("import_users", str(exc))
            return False, f"User import failed: {exc}"

        added = skipped = failed = 0
        errors = []
        for index, row in enumerate(records, start=1):
            sid = self._pick(row, "StudentId", "student_id", "ID")
            name = self._pick(row, "Name")
            password = self._pick(row, "Password")
            tel = self._pick(row, "tel", "Contact") or None
            is_admin = self._pick(row, "IsAdmin").lower() in ("1", "true", "yes", "y")
            if not password:
                failed += 1
                errors.append(f"row {index}: missing password")
                continue
            ok, message = user_service.register_user(sid, name, password, tel)
            if ok:
                added += 1
                if is_admin:
                    user_service.set_user_role(sid, True)
            elif "already registered" in message:
                skipped += 1
            else:
                failed += 1
                errors.append(f"row {index}: {message}")
        return True, self._summary("User import", added, skipped, failed, errors)

    def import_books(self, path):
        """Import books from a JSON or CSV file. Returns (bool, str)."""
        try:
            records = self._load_records(path)
        except (OSError, ValueError, UnicodeDecodeError, csv.Error) as exc:
            log_error("import_books", str(exc))
            return False, f"Book import failed: {exc}"

        added = skipped = failed = 0
        errors = []
        for index, row in enumerate(records, start=1):
            ok, message = book_service.add_book(
                self._pick(row, "BookName", "Title"),
                self._pick(row, "BookId", "ID"),
                self._pick(row, "Auth", "Author"),
                self._pick(row, "Category") or None,
                self._pick(row, "Publisher") or None,
                self._pick(row, "PublishTime", "PublicationDate") or None,
                self._pick(row, "NumStorage", "Stock") or "0",
            )
            if ok:
                added += 1
            elif "already exists" in message:
                skipped += 1
            else:
                failed += 1
                errors.append(f"row {index}: {message}")
        return True, self._summary("Book import", added, skipped, failed, errors)

    @staticmethod
    def _summary(title, added, skipped, failed, errors):
        lines = [f"{title} finished: {added} added, {skipped} skipped (duplicates), {failed} failed."]
        for error in errors[:5]:
            lines.append(f"  - {error}")
        if len(errors) > 5:
            lines.append(f"  ... and {len(errors) - 5} more error(s).")
        log_operation("IMPORT", "admin", f"{title}: added={added} skipped={skipped} failed={failed}")
        return "\n".join(lines)


data_io_service = DataIOService()
