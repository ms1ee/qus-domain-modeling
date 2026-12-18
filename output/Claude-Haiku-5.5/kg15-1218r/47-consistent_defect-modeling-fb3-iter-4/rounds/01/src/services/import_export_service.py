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

BOOK_FIELD_ALIASES = {
    "title": ("title", "bookname", "name"),
    "book_id": ("bookid", "id", "isbn"),
    "author": ("author", "auth"),
    "category": ("category",),
    "publisher": ("publisher",),
    "publish_time": ("publishtime", "publicationtime", "date"),
    "stock_quantity": ("stockquantity", "numstorage", "stock", "quantity"),
}

USER_FIELD_ALIASES = {
    "student_id": ("studentid", "id"),
    "name": ("name",),
    "password": ("password",),
    "tel": ("tel", "contact", "phone"),
    "is_admin": ("isadmin", "admin", "role"),
}


def _operator() -> str:
    user = auth_service.current_user
    return user.student_id if user else "system"


def _normalize_key(key) -> str:
    return str(key).strip().lower().replace("_", "").replace(" ", "")


def _map_record(record: dict, aliases: dict) -> dict:
    normalized = {_normalize_key(k): v for k, v in record.items() if k is not None}
    result = {}
    for field, names in aliases.items():
        result[field] = ""
        for name in names:
            if name in normalized:
                value = normalized[name]
                result[field] = "" if value is None else str(value).strip()
                break
    return result


def _default_path(name: str, extension: str) -> str:
    stamp = datetime.datetime.now().strftime("%Y%m%d_%H%M%S")
    return os.path.join(FILE_PATHS["export_dir"], f"{name}_{stamp}.{extension}")


class ImportExportService:
    """Exports users (CSV) and books (JSON); imports users and books from JSON or CSV."""

    # ----- export ---------------------------------------------------------------
    def export_users_csv(self, path: str | None = None) -> str | None:
        """Export user data as CSV (password hashes are intentionally excluded)."""
        target = path or _default_path("users", "csv")
        try:
            users = user_service.get_all_users()
            os.makedirs(os.path.dirname(os.path.abspath(target)), exist_ok=True)
            with open(target, "w", encoding="utf-8", newline="") as handle:
                writer = csv.writer(handle)
                writer.writerow(["StudentId", "Name", "IsAdmin", "tel", "CreateTime", "UpdateTime"])
                for user in users:
                    writer.writerow([user.student_id, user.name, int(user.is_admin), user.tel or "",
                                     user.create_time or "", user.update_time or ""])
        except OSError as exc:
            log_error("export_users_csv", str(exc))
            return None
        log_operation("export", _operator(), f"Exported users to {target}")
        return target

    def export_books_json(self, path: str | None = None) -> str | None:
        """Export book data as JSON."""
        target = path or _default_path("books", "json")
        try:
            books = [
                {
                    "title": book.title,
                    "book_id": book.book_id,
                    "author": book.author,
                    "category": book.category or "",
                    "publisher": book.publisher or "",
                    "publish_time": book.publish_time or "",
                    "stock_quantity": book.stock_quantity,
                }
                for book in book_service.get_all_books()
            ]
            os.makedirs(os.path.dirname(os.path.abspath(target)), exist_ok=True)
            with open(target, "w", encoding="utf-8") as handle:
                json.dump({"books": books}, handle, ensure_ascii=False, indent=2)
        except OSError as exc:
            log_error("export_books_json", str(exc))
            return None
        log_operation("export", _operator(), f"Exported books to {target}")
        return target

    # ----- import ---------------------------------------------------------------
    def _read_records(self, path: str) -> list[dict]:
        extension = os.path.splitext(path)[1].lower()
        with open(path, "r", encoding="utf-8-sig", newline="") as handle:
            if extension == ".json":
                data = json.load(handle)
                if isinstance(data, dict):
                    for key in ("books", "users", "data", "records"):
                        if isinstance(data.get(key), list):
                            data = data[key]
                            break
                    else:
                        raise ValueError("JSON object does not contain a list of records.")
                if not isinstance(data, list):
                    raise ValueError("JSON must contain a list of records.")
                return [item for item in data if isinstance(item, dict)]
            if extension == ".csv":
                return [dict(row) for row in csv.DictReader(handle)]
        raise ValueError("Unsupported file type. Use a .json or .csv file.")

    def _load(self, path: str) -> tuple[list[dict] | None, str]:
        try:
            return self._read_records(path), ""
        except FileNotFoundError:
            return None, f"File not found: {path}"
        except PermissionError:
            return None, f"Permission denied when reading: {path}"
        except (json.JSONDecodeError, ValueError, UnicodeDecodeError, csv.Error) as exc:
            return None, f"Invalid file content: {exc}"
        except OSError as exc:
            return None, f"Could not read file: {exc}"

    def import_books(self, path: str) -> tuple[bool, str]:
        records, error = self._load(path)
        if records is None:
            log_error("import_books", error)
            return False, error
        imported, failed = 0, []
        for index, record in enumerate(records, start=1):
            data = _map_record(record, BOOK_FIELD_ALIASES)
            ok, message = book_service.add_book(
                book_name=data["title"],
                book_id=data["book_id"],
                auth=data["author"],
                category=data["category"] or None,
                publisher=data["publisher"] or None,
                publish_time=data["publish_time"] or None,
                num_storage=data["stock_quantity"] or 0,
            )
            if ok:
                imported += 1
            else:
                failed.append(f"record {index}: {message}")
        log_operation("import", _operator(), f"Imported {imported} book(s) from {path}; {len(failed)} failed")
        summary = f"Import finished: {imported} imported, {len(failed)} failed."
        if failed:
            summary += " First errors: " + "; ".join(failed[:3])
        return imported > 0, summary

    def import_users(self, path: str) -> tuple[bool, str]:
        records, error = self._load(path)
        if records is None:
            log_error("import_users", error)
            return False, error
        imported, failed = 0, []
        for index, record in enumerate(records, start=1):
            data = _map_record(record, USER_FIELD_ALIASES)
            ok, message = user_service.register_user(
                data["student_id"], data["name"], data["password"], data["tel"] or None)
            if not ok:
                failed.append(f"record {index}: {message}")
                continue
            imported += 1
            if data["is_admin"].lower() in ("1", "true", "yes", "admin", "administrator"):
                user_service.set_role(data["student_id"], True)
        log_operation("import", _operator(), f"Imported {imported} user(s) from {path}; {len(failed)} failed")
        summary = f"Import finished: {imported} imported, {len(failed)} failed."
        if failed:
            summary += " First errors: " + "; ".join(failed[:3])
        return imported > 0, summary


import_export_service = ImportExportService()
