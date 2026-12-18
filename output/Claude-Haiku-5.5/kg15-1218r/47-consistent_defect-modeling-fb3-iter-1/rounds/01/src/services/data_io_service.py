"""Import and export of user and book data in JSON and CSV formats."""
import csv
import json
import os

from config.settings import FILE_PATHS
from services.book_service import book_service
from services.user_service import user_service
from utils.logger import log_error, log_operation

USER_EXPORT_FIELDS = ["StudentId", "Name", "IsAdmin", "tel", "CreateTime", "UpdateTime"]
BOOK_EXPORT_FIELDS = ["BookId", "BookName", "Auth", "Category", "Publisher", "PublishTime",
                      "NumStorage", "NumCanBorrow", "NumBookinged"]

KEY_ALIASES = {
    "student_id": ("StudentId", "student_id", "StudentID"),
    "name": ("Name", "name"),
    "password": ("Password", "password"),
    "is_admin": ("IsAdmin", "is_admin", "admin"),
    "tel": ("tel", "Tel", "contact", "phone"),
    "book_id": ("BookId", "book_id", "id"),
    "book_name": ("BookName", "book_name", "title", "Title"),
    "auth": ("Auth", "author", "Author", "auth"),
    "category": ("Category", "category"),
    "publisher": ("Publisher", "publisher"),
    "publish_time": ("PublishTime", "publish_time", "publication_time"),
    "num_storage": ("NumStorage", "num_storage", "stock", "quantity"),
}


def _operator() -> str:
    from services.auth_service import auth_service  # lazy import avoids a circular dependency
    user = auth_service.current_user
    return user.student_id if user else "system"


def _pick(record: dict, field: str) -> str:
    for key in KEY_ALIASES[field]:
        if key in record and record[key] is not None:
            return str(record[key]).strip()
    return ""


class DataIOService:
    """Exports and imports users and books. Methods return (success, message)."""

    # ----- export ----------------------------------------------------------
    def export_users(self, path: str) -> tuple:
        rows = [
            {
                "StudentId": user.student_id,
                "Name": user.name,
                "IsAdmin": user.is_admin,
                "tel": user.tel or "",
                "CreateTime": user.create_time or "",
                "UpdateTime": user.update_time or "",
            }
            for user in user_service.get_all_users()
        ]
        return self._write(path, rows, USER_EXPORT_FIELDS, "users")

    def export_books(self, path: str) -> tuple:
        rows = [book.to_row() for book in book_service.get_all_books()]
        return self._write(path, rows, BOOK_EXPORT_FIELDS, "books")

    def _write(self, path: str, rows: list, fields: list, label: str) -> tuple:
        if not path:
            return False, "No output path was given."
        extension = os.path.splitext(path)[1].lower()
        if extension not in (".json", ".csv"):
            return False, "Unsupported file type. Use a .json or .csv extension."
        try:
            directory = os.path.dirname(os.path.abspath(path))
            os.makedirs(directory, exist_ok=True)
            if extension == ".json":
                with open(path, "w", encoding="utf-8") as handle:
                    json.dump(rows, handle, ensure_ascii=False, indent=2)
            else:
                with open(path, "w", newline="", encoding="utf-8-sig") as handle:
                    writer = csv.DictWriter(handle, fieldnames=fields)
                    writer.writeheader()
                    writer.writerows(rows)
        except PermissionError:
            log_error("export_data", f"Permission denied: {path}")
            return False, f"Permission denied while writing {path}."
        except OSError as exc:
            log_error("export_data", f"{path}: {exc}")
            return False, f"Could not write file: {exc}"
        log_operation("export_data", _operator(), f"Exported {len(rows)} {label} to {path}")
        return True, f"Exported {len(rows)} {label} record(s) to {path}."

    # ----- import ----------------------------------------------------------
    @staticmethod
    def _read(path: str) -> list:
        extension = os.path.splitext(path)[1].lower()
        if extension == ".json":
            with open(path, encoding="utf-8-sig") as handle:
                data = json.load(handle)
            if isinstance(data, dict):
                for key in ("users", "books", "records", "data"):
                    if isinstance(data.get(key), list):
                        data = data[key]
                        break
            if not isinstance(data, list):
                raise ValueError("JSON file must contain a list of records.")
            return data
        if extension == ".csv":
            with open(path, newline="", encoding="utf-8-sig") as handle:
                return list(csv.DictReader(handle))
        raise ValueError("Unsupported file type. Use a .json or .csv file.")

    def _load_records(self, path: str):
        try:
            return self._read(path), None
        except FileNotFoundError:
            return None, f"File not found: {path}"
        except PermissionError:
            return None, f"Permission denied while reading {path}."
        except (json.JSONDecodeError, UnicodeDecodeError, ValueError, OSError) as exc:
            log_error("import_data", f"{path}: {exc}")
            return None, f"Could not read file: {exc}"

    def import_users(self, path: str) -> tuple:
        records, error = self._load_records(path)
        if error:
            return False, error
        created, skipped = 0, []
        for index, record in enumerate(records, start=1):
            if not isinstance(record, dict):
                skipped.append(f"record {index}: not an object")
                continue
            sid = _pick(record, "student_id")
            ok, message = user_service.register_user(sid, _pick(record, "name"),
                                                     _pick(record, "password"), _pick(record, "tel") or None)
            if not ok:
                skipped.append(f"record {index}: {message}")
                continue
            created += 1
            if _pick(record, "is_admin") in ("1", "true", "True"):
                user_service.set_role(sid, True)
        log_operation("import_data", _operator(), f"Imported {created} user(s) from {path}")
        summary = f"Imported {created} user(s); skipped {len(skipped)}."
        if skipped:
            summary += " Issues: " + "; ".join(skipped[:5]) + (" ..." if len(skipped) > 5 else "")
        return created > 0, summary

    def import_books(self, path: str) -> tuple:
        records, error = self._load_records(path)
        if error:
            return False, error
        created, skipped = 0, []
        for index, record in enumerate(records, start=1):
            if not isinstance(record, dict):
                skipped.append(f"record {index}: not an object")
                continue
            stock = _pick(record, "num_storage") or 0
            ok, message = book_service.add_book(
                _pick(record, "book_name"),
                _pick(record, "book_id"),
                _pick(record, "auth"),
                _pick(record, "category") or None,
                _pick(record, "publisher") or None,
                _pick(record, "publish_time") or None,
                stock,
            )
            if ok:
                created += 1
            else:
                skipped.append(f"record {index}: {message}")
        log_operation("import_data", _operator(), f"Imported {created} book(s) from {path}")
        summary = f"Imported {created} book(s); skipped {len(skipped)}."
        if skipped:
            summary += " Issues: " + "; ".join(skipped[:5]) + (" ..." if len(skipped) > 5 else "")
        return created > 0, summary


data_io_service = DataIOService()

DEFAULT_EXPORT_DIR = FILE_PATHS["export_dir"]
