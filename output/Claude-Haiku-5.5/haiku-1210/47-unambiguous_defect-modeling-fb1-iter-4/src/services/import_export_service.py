"""Import and export of user and book data in JSON and CSV formats."""
import csv
import json
import os
import re

from services.book_service import book_service
from services.user_service import user_service
from utils.logger import log_error, log_operation

BOOK_EXPORT_FIELDS = ["BookId", "BookName", "Auth", "Category", "Publisher", "PublishTime",
                      "NumStorage", "NumCanBorrow", "NumBookinged"]
USER_EXPORT_FIELDS = ["StudentId", "Name", "IsAdmin", "tel", "CreateTime", "UpdateTime"]

_BOOK_ALIASES = {
    "bookname": "book_name", "title": "book_name",
    "bookid": "book_id", "id": "book_id", "isbn": "book_id",
    "auth": "auth", "author": "auth",
    "category": "category",
    "publisher": "publisher",
    "publishtime": "publish_time", "publishdate": "publish_time", "publicationtime": "publish_time",
    "numstorage": "num_storage", "stock": "num_storage", "quantity": "num_storage",
    "stockquantity": "num_storage",
}
_USER_ALIASES = {
    "studentid": "student_id", "id": "student_id",
    "name": "name",
    "password": "password",
    "tel": "tel", "contact": "tel",
    "isadmin": "is_admin", "admin": "is_admin",
}


def _file_error(exc):
    if isinstance(exc, FileNotFoundError):
        return "File or folder not found."
    if isinstance(exc, PermissionError):
        return "Permission denied. Check the file permissions."
    return "File operation failed. See logs/system.log for details."


def _normalize(record, aliases):
    result = {}
    for key, value in record.items():
        if key is None:
            continue
        norm = re.sub(r"[\s_\-]", "", str(key)).lower()
        if norm in aliases:
            result[aliases[norm]] = value
    return result


def _load_records(file_path, aliases):
    ext = os.path.splitext(file_path)[1].lower()
    try:
        if ext == ".json":
            with open(file_path, "r", encoding="utf-8") as handle:
                data = json.load(handle)
            if isinstance(data, dict):
                data = data.get("books") or data.get("users") or data.get("data") or []
            if not isinstance(data, list):
                return None, "The JSON file must contain a list of records."
            records = [item for item in data if isinstance(item, dict)]
        elif ext == ".csv":
            with open(file_path, "r", encoding="utf-8-sig", newline="") as handle:
                records = list(csv.DictReader(handle))
        else:
            return None, "Unsupported file type. Use a .json or .csv file."
    except (FileNotFoundError, PermissionError, OSError) as exc:
        log_error("IMPORT_READ", f"{file_path}: {exc}")
        return None, _file_error(exc)
    except ValueError as exc:
        log_error("IMPORT_PARSE", f"{file_path}: {exc}")
        return None, "The file content is invalid and could not be parsed."
    return [_normalize(record, aliases) for record in records], ""


def _ensure_parent(path):
    os.makedirs(os.path.dirname(os.path.abspath(path)), exist_ok=True)


class ImportExportService:
    def _write_csv(self, file_path, fields, rows, label):
        try:
            _ensure_parent(file_path)
            with open(file_path, "w", encoding="utf-8", newline="") as handle:
                writer = csv.DictWriter(handle, fieldnames=fields, extrasaction="ignore")
                writer.writeheader()
                writer.writerows(rows)
        except OSError as exc:
            log_error("EXPORT", f"{label}: {exc}")
            return False, _file_error(exc)
        log_operation("EXPORT", None, f"{label} ({len(rows)} records) to {file_path}")
        return True, f"Exported {len(rows)} {label} record(s) to {file_path}."

    def _write_json(self, file_path, rows, label):
        try:
            _ensure_parent(file_path)
            with open(file_path, "w", encoding="utf-8") as handle:
                json.dump(rows, handle, ensure_ascii=False, indent=2, default=str)
        except OSError as exc:
            log_error("EXPORT", f"{label}: {exc}")
            return False, _file_error(exc)
        log_operation("EXPORT", None, f"{label} ({len(rows)} records) to {file_path}")
        return True, f"Exported {len(rows)} {label} record(s) to {file_path}."

    def export_users(self, file_path, fmt="csv"):
        """Export users without password hashes."""
        rows = [{field: user.get(field) for field in USER_EXPORT_FIELDS} for user in user_service.get_all_users()]
        if fmt == "csv":
            return self._write_csv(file_path, USER_EXPORT_FIELDS, rows, "user")
        if fmt == "json":
            return self._write_json(file_path, rows, "user")
        return False, "Unsupported export format. Use csv or json."

    def export_books(self, file_path, fmt="json"):
        rows = [{field: book.get(field) for field in BOOK_EXPORT_FIELDS} for book in book_service.get_all_books()]
        if fmt == "json":
            return self._write_json(file_path, rows, "book")
        if fmt == "csv":
            return self._write_csv(file_path, BOOK_EXPORT_FIELDS, rows, "book")
        return False, "Unsupported export format. Use json or csv."

    def import_books(self, file_path):
        records, err = _load_records(file_path, _BOOK_ALIASES)
        if records is None:
            return False, err
        if not records:
            return False, "No records were found in the file."
        added, skipped, problems = 0, 0, []
        for rec in records:
            stock = rec.get("num_storage")
            if stock is None or str(stock).strip() == "":
                stock = 0
            ok, msg = book_service.add_book(
                rec.get("book_name"), rec.get("book_id"), rec.get("auth"),
                rec.get("category") or None, rec.get("publisher") or None,
                rec.get("publish_time") or None, stock,
            )
            if ok:
                added += 1
            else:
                skipped += 1
                if len(problems) < 5:
                    problems.append(f"{rec.get('book_id')}: {msg}")
        summary = f"Import finished: {added} book(s) added, {skipped} skipped."
        if problems:
            summary += " Examples of skipped records: " + " | ".join(problems)
        log_operation("IMPORT_BOOKS", None, summary)
        return True, summary

    def import_users(self, file_path):
        records, err = _load_records(file_path, _USER_ALIASES)
        if records is None:
            return False, err
        if not records:
            return False, "No records were found in the file."
        added, skipped, problems = 0, 0, []
        for rec in records:
            ok, msg = user_service.create_user_from_import(
                rec.get("student_id"), rec.get("name"), rec.get("password"),
                rec.get("tel") or None, rec.get("is_admin", 0),
            )
            if ok:
                added += 1
            else:
                skipped += 1
                if len(problems) < 5:
                    problems.append(f"{rec.get('student_id')}: {msg}")
        summary = f"Import finished: {added} user(s) added, {skipped} skipped."
        if problems:
            summary += " Examples of skipped records: " + " | ".join(problems)
        log_operation("IMPORT_USERS", None, summary)
        return True, summary


import_export_service = ImportExportService()
