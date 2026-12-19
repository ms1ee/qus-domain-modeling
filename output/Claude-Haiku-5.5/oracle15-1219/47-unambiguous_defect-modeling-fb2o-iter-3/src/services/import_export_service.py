"""Import and export of user and book data in JSON and CSV formats."""

import csv
import json
import os
from datetime import datetime
from typing import List, Optional, Tuple

from config.settings import FILE_PATHS
from services.book_service import book_service
from services.user_service import user_service
from utils.logger import log_error, log_operation

BOOK_COLUMNS = ["BookName", "BookId", "Auth", "Category", "Publisher", "PublishTime", "NumStorage"]
USER_COLUMNS = ["StudentId", "Name", "IsAdmin", "tel", "CreateTime"]

BOOK_KEY_MAP = {
    "bookname": "BookName", "title": "BookName",
    "bookid": "BookId", "id": "BookId", "isbn": "BookId",
    "auth": "Auth", "author": "Auth",
    "category": "Category",
    "publisher": "Publisher",
    "publishtime": "PublishTime", "publishdate": "PublishTime", "date": "PublishTime",
    "numstorage": "NumStorage", "stock": "NumStorage", "quantity": "NumStorage",
}
USER_KEY_MAP = {
    "studentid": "StudentId", "id": "StudentId",
    "name": "Name",
    "password": "Password",
    "isadmin": "IsAdmin", "admin": "IsAdmin", "role": "IsAdmin",
    "tel": "tel", "contact": "tel", "phone": "tel",
}


def _normalize_key(key) -> str:
    return str(key).strip().lower().replace("_", "").replace(" ", "")


def _map_record(record, key_map) -> dict:
    if not isinstance(record, dict):
        raise ValueError("each record must be an object or a CSV row")
    result = {}
    for key, value in record.items():
        canonical = key_map.get(_normalize_key(key))
        if canonical and canonical not in result:
            result[canonical] = value
    return result


def _blank_to_none(value) -> Optional[str]:
    if value is None:
        return None
    text = str(value).strip()
    return text or None


def _read_records(path) -> list:
    extension = os.path.splitext(path)[1].lower()
    if extension == ".json":
        with open(path, "r", encoding="utf-8-sig") as handle:
            data = json.load(handle)
        if isinstance(data, dict):
            lists = [value for value in data.values() if isinstance(value, list)]
            if not lists:
                raise ValueError("the JSON object contains no list of records")
            data = lists[0]
        if not isinstance(data, list):
            raise ValueError("the JSON content must be a list of records")
        return data
    if extension == ".csv":
        with open(path, "r", newline="", encoding="utf-8-sig") as handle:
            return list(csv.DictReader(handle))
    raise ValueError("unsupported file type; use .json or .csv")


def _write_json(path, data):
    with open(path, "w", encoding="utf-8") as handle:
        json.dump(data, handle, ensure_ascii=False, indent=2)


def _write_csv(path, columns, rows):
    with open(path, "w", newline="", encoding="utf-8-sig") as handle:
        writer = csv.DictWriter(handle, fieldnames=columns)
        writer.writeheader()
        for row in rows:
            writer.writerow(row)


class ImportExportService:
    """Exports user/book data and imports records from JSON or CSV files."""

    # ----- helpers -------------------------------------------------------------
    @staticmethod
    def _target_path(base_name, extension, path=None) -> str:
        if path:
            return path
        os.makedirs(FILE_PATHS["export_dir"], exist_ok=True)
        stamp = datetime.now().strftime("%Y%m%d_%H%M%S")
        return os.path.join(FILE_PATHS["export_dir"], f"{base_name}_{stamp}.{extension}")

    @staticmethod
    def _user_records() -> list:
        # Password hashes are deliberately not exported.
        return [{
            "StudentId": user.student_id,
            "Name": user.name,
            "IsAdmin": user.is_admin,
            "tel": user.tel or "",
            "CreateTime": user.create_time or "",
        } for user in user_service.get_all_users()]

    @staticmethod
    def _book_records() -> list:
        return [{
            "BookName": book.book_name,
            "BookId": book.book_id,
            "Auth": book.auth,
            "Category": book.category or "",
            "Publisher": book.publisher or "",
            "PublishTime": book.publish_time or "",
            "NumStorage": book.num_storage,
        } for book in book_service.get_all_books()]

    def _export(self, kind, extension, path, rows, columns, writer_fn) -> Optional[str]:
        try:
            target = self._target_path(kind, extension, path)
            writer_fn(target, rows, columns)
        except (OSError, csv.Error, TypeError, ValueError) as exc:
            log_error("EXPORT", f"{kind} export failed: {exc}")
            return None
        log_operation("EXPORT", None, f"{kind} -> {target}")
        return target

    # ----- export --------------------------------------------------------------
    def export_users_csv(self, path=None) -> Optional[str]:
        return self._export("users", "csv", path, self._user_records(), USER_COLUMNS,
                            lambda p, r, c: _write_csv(p, c, r))

    def export_users_json(self, path=None) -> Optional[str]:
        return self._export("users", "json", path, self._user_records(), USER_COLUMNS,
                            lambda p, r, c: _write_json(p, r))

    def export_books_json(self, path=None) -> Optional[str]:
        return self._export("books", "json", path, self._book_records(), BOOK_COLUMNS,
                            lambda p, r, c: _write_json(p, r))

    def export_books_csv(self, path=None) -> Optional[str]:
        return self._export("books", "csv", path, self._book_records(), BOOK_COLUMNS,
                            lambda p, r, c: _write_csv(p, c, r))

    # ----- import --------------------------------------------------------------
    @staticmethod
    def _load(file_path):
        if not file_path:
            return None, "No file path was given."
        try:
            return _read_records(file_path), None
        except FileNotFoundError:
            return None, "File not found."
        except PermissionError:
            return None, "Permission denied while reading the file."
        except csv.Error as exc:
            return None, f"Invalid CSV file: {exc}"
        except ValueError as exc:
            return None, f"Invalid file content: {exc}"
        except OSError as exc:
            return None, f"Cannot read the file: {exc}"

    @staticmethod
    def _summarize(kind, added, total, skipped) -> Tuple[bool, str]:
        if total == 0:
            return False, f"No {kind} records were found in the file."
        summary = f"Imported {added} of {total} {kind} record(s)."
        if skipped:
            summary += f" Skipped {len(skipped)}: " + "; ".join(skipped[:5])
            if len(skipped) > 5:
                summary += " ..."
        log_operation("IMPORT", None, summary)
        return added > 0, summary

    def import_books(self, file_path) -> Tuple[bool, str]:
        records, error = self._load(file_path)
        if error:
            return False, error
        added, skipped = 0, []
        for index, raw in enumerate(records, start=1):
            try:
                rec = _map_record(raw, BOOK_KEY_MAP)
            except ValueError as exc:
                skipped.append(f"row {index}: {exc}")
                continue
            stock = rec.get("NumStorage")
            if _blank_to_none(stock) is None:
                stock = 0
            ok, msg = book_service.add_book(
                book_name=rec.get("BookName") or "",
                book_id=rec.get("BookId") or "",
                auth=rec.get("Auth") or "",
                category=_blank_to_none(rec.get("Category")),
                publisher=_blank_to_none(rec.get("Publisher")),
                publish_time=_blank_to_none(rec.get("PublishTime")),
                num_storage=stock,
            )
            if ok:
                added += 1
            else:
                skipped.append(f"row {index}: {msg}")
        return self._summarize("book", added, len(records), skipped)

    def import_users(self, file_path) -> Tuple[bool, str]:
        records, error = self._load(file_path)
        if error:
            return False, error
        added, skipped = 0, []
        for index, raw in enumerate(records, start=1):
            try:
                rec = _map_record(raw, USER_KEY_MAP)
            except ValueError as exc:
                skipped.append(f"row {index}: {exc}")
                continue
            role_text = str(rec.get("IsAdmin") or "0").strip().lower()
            is_admin = 1 if role_text in ("1", "true", "yes", "y", "admin") else 0
            ok, msg = user_service.create_user(
                student_id=rec.get("StudentId") or "",
                name=rec.get("Name") or "",
                password=rec.get("Password") or "",
                tel=_blank_to_none(rec.get("tel")),
                is_admin=is_admin,
            )
            if ok:
                added += 1
            else:
                skipped.append(f"row {index}: {msg}")
        return self._summarize("user", added, len(records), skipped)


import_export_service = ImportExportService()
