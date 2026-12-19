"""Data import and export in JSON and CSV formats."""
import csv
import json
import os

from services.auth_service import auth_service
from services.book_service import book_service
from services.user_service import user_service
from utils.logger import log_error, log_operation

USER_COLUMNS = ["StudentId", "Name", "IsAdmin", "tel", "CreateTime", "UpdateTime"]
BOOK_COLUMNS = ["BookName", "BookId", "Auth", "Category", "Publisher", "PublishTime",
                "NumStorage", "NumCanBorrow", "NumBookinged"]


def _format_of(path):
    ext = os.path.splitext(str(path))[1].lower()
    return {".csv": "csv", ".json": "json"}.get(ext)


def _operator():
    user = auth_service.current_user
    return user.student_id if user else "system"


def _pick(record, *keys):
    """Return the first non-empty value among keys (case-insensitive)."""
    lowered = {str(k).strip().lower(): v for k, v in record.items()}
    for key in keys:
        value = lowered.get(key)
        if value is not None and str(value).strip() != "":
            return str(value).strip()
    return ""


class DataIOService:
    """Exports users (CSV or JSON, chosen by extension) and books; imports JSON or CSV files."""

    def _write(self, path, fmt, records, columns):
        directory = os.path.dirname(os.path.abspath(path))
        os.makedirs(directory, exist_ok=True)
        if fmt == "csv":
            with open(path, "w", encoding="utf-8", newline="") as handle:
                writer = csv.DictWriter(handle, fieldnames=columns)
                writer.writeheader()
                writer.writerows(records)
        else:
            with open(path, "w", encoding="utf-8") as handle:
                json.dump(records, handle, ensure_ascii=False, indent=2)

    def _read(self, path):
        fmt = _format_of(path)
        if fmt == "json":
            with open(path, "r", encoding="utf-8") as handle:
                data = json.load(handle)
            if isinstance(data, dict):
                data = next((v for v in data.values() if isinstance(v, list)), [])
            if not isinstance(data, list):
                raise ValueError("JSON file must contain a list of records.")
            return [dict(r) for r in data if isinstance(r, dict)]
        if fmt == "csv":
            with open(path, "r", encoding="utf-8-sig", newline="") as handle:
                return list(csv.DictReader(handle))
        raise ValueError("Unsupported file format. Use a .csv or .json file.")

    def export_users(self, path):
        fmt = _format_of(path)
        if fmt is None:
            return False, "Unsupported export format. Use a .csv or .json file name."
        try:
            records = [{
                "StudentId": u.student_id,
                "Name": u.name,
                "IsAdmin": u.is_admin,
                "tel": u.tel or "",
                "CreateTime": u.create_time or "",
                "UpdateTime": u.update_time or "",
            } for u in user_service.get_all_users()]
            self._write(path, fmt, records, USER_COLUMNS)
            log_operation("DATA_EXPORT", _operator(), f"Exported {len(records)} users to {path}")
            return True, f"Exported {len(records)} user(s) to {path}."
        except (OSError, TypeError, ValueError) as exc:
            log_error("export_users", str(exc))
            return False, f"Export failed: {exc}"

    def export_books(self, path):
        fmt = _format_of(path)
        if fmt is None:
            return False, "Unsupported export format. Use a .csv or .json file name."
        try:
            records = [{
                "BookName": b.book_name,
                "BookId": b.book_id,
                "Auth": b.auth,
                "Category": b.category or "",
                "Publisher": b.publisher or "",
                "PublishTime": b.publish_time or "",
                "NumStorage": b.num_storage,
                "NumCanBorrow": b.num_can_borrow,
                "NumBookinged": b.num_bookinged,
            } for b in book_service.get_all_books()]
            self._write(path, fmt, records, BOOK_COLUMNS)
            log_operation("DATA_EXPORT", _operator(), f"Exported {len(records)} books to {path}")
            return True, f"Exported {len(records)} book(s) to {path}."
        except (OSError, TypeError, ValueError) as exc:
            log_error("export_books", str(exc))
            return False, f"Export failed: {exc}"

    def import_books(self, path):
        try:
            records = self._read(path)
        except FileNotFoundError:
            log_error("import_books", f"File not found: {path}")
            return False, f"File not found: {path}"
        except PermissionError:
            log_error("import_books", f"Permission denied: {path}")
            return False, f"Permission denied when reading: {path}"
        except (OSError, ValueError) as exc:
            log_error("import_books", str(exc))
            return False, f"Could not read the file: {exc}"

        added, failures = 0, []
        for index, rec in enumerate(records, 1):
            ok, msg = book_service.add_book(
                book_name=_pick(rec, "bookname", "book_name", "title"),
                book_id=_pick(rec, "bookid", "book_id", "id"),
                auth=_pick(rec, "auth", "author"),
                category=_pick(rec, "category") or None,
                publisher=_pick(rec, "publisher") or None,
                publish_time=_pick(rec, "publishtime", "publish_time") or None,
                num_storage=_pick(rec, "numstorage", "num_storage", "stock") or "0",
            )
            if ok:
                added += 1
            else:
                failures.append(f"record {index}: {msg}")

        summary = f"Imported {added} of {len(records)} book(s)."
        if failures:
            summary += " Failures: " + "; ".join(failures[:5])
            if len(failures) > 5:
                summary += f" (and {len(failures) - 5} more)"
        log_operation("DATA_IMPORT", _operator(), f"Books import from {path}: {added} added")
        return not failures, summary

    def import_users(self, path):
        try:
            records = self._read(path)
        except FileNotFoundError:
            log_error("import_users", f"File not found: {path}")
            return False, f"File not found: {path}"
        except PermissionError:
            log_error("import_users", f"Permission denied: {path}")
            return False, f"Permission denied when reading: {path}"
        except (OSError, ValueError) as exc:
            log_error("import_users", str(exc))
            return False, f"Could not read the file: {exc}"

        operator = _operator()
        added, failures = 0, []
        for index, rec in enumerate(records, 1):
            sid = _pick(rec, "studentid", "student_id")
            ok, msg = user_service.register_user(
                sid,
                _pick(rec, "name"),
                _pick(rec, "password"),
                _pick(rec, "tel", "contact") or None,
            )
            if not ok:
                failures.append(f"record {index}: {msg}")
                continue
            added += 1
            if _pick(rec, "isadmin", "is_admin") in ("1", "true", "yes"):
                user_service.set_user_role(sid, True, operator)

        summary = f"Imported {added} of {len(records)} user(s)."
        if failures:
            summary += " Failures: " + "; ".join(failures[:5])
            if len(failures) > 5:
                summary += f" (and {len(failures) - 5} more)"
        log_operation("DATA_IMPORT", operator, f"Users import from {path}: {added} added")
        return not failures, summary


data_io_service = DataIOService()
