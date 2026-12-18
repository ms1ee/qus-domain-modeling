"""Import and export of user and book data in JSON and CSV formats."""
import csv
import json
from datetime import datetime
from pathlib import Path

from config.settings import EXPORT_DIR
from services.book_service import book_service
from services.user_service import user_service
from utils.logger import log_error, log_operation

USER_EXPORT_FIELDS = ["StudentId", "Name", "IsAdmin", "tel", "CreateTime", "UpdateTime"]
BOOK_EXPORT_FIELDS = ["BookName", "BookId", "Auth", "Category", "Publisher", "PublishTime",
                      "NumStorage", "NumCanBorrow", "NumBookinged", "CreateTime", "UpdateTime"]


def _describe(exc: Exception) -> str:
    if isinstance(exc, FileNotFoundError):
        return "file not found"
    if isinstance(exc, PermissionError):
        return "permission denied"
    return "invalid file content"


def _pick(record: dict, *names):
    """Return the first non-empty value among the candidate key names (case-insensitive)."""
    lowered = {str(k).strip().lower(): v for k, v in record.items() if k is not None}
    for name in names:
        value = lowered.get(name.lower())
        if value is not None and str(value).strip() != "":
            return str(value).strip()
    return None


class IOService:
    """Exports and imports data files."""

    def _default_path(self, kind: str, extension: str) -> Path:
        stamp = datetime.now().strftime("%Y%m%d_%H%M%S")
        return Path(EXPORT_DIR) / f"{kind}_{stamp}.{extension}"

    def _write(self, records, fields, file_format, path):
        target = Path(path)
        target.parent.mkdir(parents=True, exist_ok=True)
        if file_format == "csv":
            with open(target, "w", newline="", encoding="utf-8-sig") as handle:
                writer = csv.DictWriter(handle, fieldnames=fields, extrasaction="ignore")
                writer.writeheader()
                writer.writerows(records)
        elif file_format == "json":
            with open(target, "w", encoding="utf-8") as handle:
                json.dump(records, handle, ensure_ascii=False, indent=2)
        else:
            raise ValueError("Unsupported export format.")
        return str(target)

    def export_users(self, file_format="csv", path=None):
        """Export user data (password hashes are excluded). Returns the file path or None."""
        records = [u.to_dict() for u in user_service.get_all_users()]
        target = path or self._default_path("users", file_format)
        try:
            saved = self._write(records, USER_EXPORT_FIELDS, file_format, target)
        except (OSError, ValueError) as exc:
            log_error("export_users", f"{_describe(exc)}: {exc}")
            return None
        log_operation("EXPORT", "system", f"users -> {saved}")
        return saved

    def export_books(self, file_format="json", path=None):
        """Export book data. Returns the file path or None."""
        records = [b.to_dict() for b in book_service.get_all_books()]
        target = path or self._default_path("books", file_format)
        try:
            saved = self._write(records, BOOK_EXPORT_FIELDS, file_format, target)
        except (OSError, ValueError) as exc:
            log_error("export_books", f"{_describe(exc)}: {exc}")
            return None
        log_operation("EXPORT", "system", f"books -> {saved}")
        return saved

    def _read_records(self, path) -> list:
        source = Path(path)
        if not source.is_file():
            raise FileNotFoundError(str(source))
        extension = source.suffix.lower()
        if extension == ".json":
            with open(source, encoding="utf-8-sig") as handle:
                data = json.load(handle)
            if isinstance(data, dict):
                candidates = [v for v in data.values() if isinstance(v, list)]
                data = candidates[0] if candidates else [data]
            if not isinstance(data, list):
                raise ValueError("JSON must contain a list of records.")
            return [item for item in data if isinstance(item, dict)]
        if extension == ".csv":
            with open(source, newline="", encoding="utf-8-sig") as handle:
                return list(csv.DictReader(handle))
        raise ValueError("Unsupported file type. Use .json or .csv.")

    def import_users(self, path):
        """Import users; passwords are hashed on registration. Returns (bool, message)."""
        try:
            records = self._read_records(path)
        except (OSError, ValueError) as exc:
            log_error("import_users", f"{_describe(exc)}: {exc}")
            return False, f"Cannot read the file: {_describe(exc)}."
        imported, errors = 0, []
        for index, record in enumerate(records, start=1):
            sid = _pick(record, "StudentId", "student_id", "id")
            name = _pick(record, "Name", "name")
            password = _pick(record, "Password", "password")
            contact = _pick(record, "tel", "contact", "phone")
            admin_flag = _pick(record, "IsAdmin", "is_admin") or "0"
            if not password:
                errors.append(f"record {index}: password missing")
                continue
            ok, message = user_service.register_user(sid or "", name or "", password, contact)
            if not ok:
                errors.append(f"record {index}: {message}")
                continue
            if admin_flag.lower() in ("1", "true", "yes"):
                user_service.set_admin_flag(sid, True)
            imported += 1
        log_operation("IMPORT", "system", f"users imported={imported} skipped={len(errors)}")
        return True, self._summary("users", imported, errors)

    def import_books(self, path):
        """Import books; duplicate or invalid records are skipped. Returns (bool, message)."""
        try:
            records = self._read_records(path)
        except (OSError, ValueError) as exc:
            log_error("import_books", f"{_describe(exc)}: {exc}")
            return False, f"Cannot read the file: {_describe(exc)}."
        imported, errors = 0, []
        for index, record in enumerate(records, start=1):
            stock_text = _pick(record, "NumStorage", "num_storage", "stock") or "0"
            try:
                int(stock_text)
            except ValueError:
                errors.append(f"record {index}: invalid stock quantity")
                continue
            ok, message = book_service.add_book(
                _pick(record, "BookName", "book_name", "title") or "",
                _pick(record, "BookId", "book_id", "id") or "",
                _pick(record, "Auth", "author", "auth") or "",
                _pick(record, "Category", "category"),
                _pick(record, "Publisher", "publisher"),
                _pick(record, "PublishTime", "publish_time"),
                int(stock_text),
            )
            if not ok:
                errors.append(f"record {index}: {message}")
                continue
            imported += 1
        log_operation("IMPORT", "system", f"books imported={imported} skipped={len(errors)}")
        return True, self._summary("books", imported, errors)

    @staticmethod
    def _summary(kind, imported, errors) -> str:
        message = f"Imported {imported} {kind}; {len(errors)} record(s) skipped."
        if errors:
            message += " First problems: " + "; ".join(errors[:5])
        return message


io_service = IOService()
