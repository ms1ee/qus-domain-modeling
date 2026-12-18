"""Batch import and export of users (CSV) and books (JSON), plus JSON/CSV import."""
from __future__ import annotations

import csv
import datetime
import json
import os
from dataclasses import asdict

from config.settings import FILE_PATHS
from services.book_service import book_service
from services.user_service import user_service
from utils.logger import log_error, log_operation


def _default_path(kind: str, ext: str) -> str:
    stamp = datetime.datetime.now().strftime("%Y%m%d_%H%M%S")
    return os.path.join(FILE_PATHS["export_dir"], f"{kind}_export_{stamp}.{ext}")


def _normalise(record: dict) -> dict:
    result = {}
    for key, value in record.items():
        norm = str(key).lower().replace("_", "").replace(" ", "")
        result[norm] = "" if value is None else str(value).strip()
    return result


def _get(norm: dict, *names) -> str:
    for name in names:
        if norm.get(name):
            return norm[name]
    return ""


class DataIOService:
    # ----- export -----
    def export_users_csv(self, path=None):
        """Export users as CSV (password hashes are intentionally excluded)."""
        target = path or _default_path("users", "csv")
        try:
            users = user_service.get_all_users()
            os.makedirs(os.path.dirname(os.path.abspath(target)), exist_ok=True)
            with open(target, "w", newline="", encoding="utf-8") as handle:
                writer = csv.writer(handle)
                writer.writerow(["StudentId", "Name", "IsAdmin", "tel", "CreateTime", "UpdateTime"])
                for user in users:
                    writer.writerow([user.studentId, user.name, user.isAdmin, user.tel or "",
                                     user.createTime or "", user.updateTime or ""])
        except OSError as exc:
            log_error("export_users", f"{target}: {exc}")
            return False, "Export failed: the file could not be written. Check the path and permissions."
        log_operation("export", "admin", f"users -> {target}")
        return True, f"Exported {len(users)} user(s) to {target}"

    def export_books_json(self, path=None):
        target = path or _default_path("books", "json")
        try:
            books = [asdict(b) for b in book_service.get_all_books()]
            os.makedirs(os.path.dirname(os.path.abspath(target)), exist_ok=True)
            with open(target, "w", encoding="utf-8") as handle:
                json.dump(books, handle, ensure_ascii=False, indent=2)
        except OSError as exc:
            log_error("export_books", f"{target}: {exc}")
            return False, "Export failed: the file could not be written. Check the path and permissions."
        log_operation("export", "admin", f"books -> {target}")
        return True, f"Exported {len(books)} book(s) to {target}"

    # ----- import -----
    def _load_records(self, path):
        """Return (records, error). Supports JSON (list or dict wrapping a list) and CSV."""
        ext = os.path.splitext(path)[1].lower()
        try:
            if ext == ".json":
                with open(path, encoding="utf-8") as handle:
                    data = json.load(handle)
                if isinstance(data, dict):
                    lists = [v for v in data.values() if isinstance(v, list)]
                    if not lists:
                        return None, "JSON file must contain a list of records."
                    data = lists[0]
                if not isinstance(data, list):
                    return None, "JSON file must contain a list of records."
                return [r for r in data if isinstance(r, dict)], None
            if ext == ".csv":
                with open(path, newline="", encoding="utf-8") as handle:
                    return list(csv.DictReader(handle)), None
            return None, "Unsupported file type. Use a .json or .csv file."
        except FileNotFoundError:
            return None, "File not found."
        except PermissionError:
            return None, "Permission denied while reading the file."
        except (json.JSONDecodeError, UnicodeDecodeError):
            return None, "The file is not valid JSON or UTF-8 text."
        except OSError:
            return None, "The file could not be read."

    def import_books(self, path):
        records, error = self._load_records(path)
        if error:
            return False, error
        ok_count, failures = 0, []
        for raw in records:
            norm = _normalise(raw)
            ok, msg = book_service.add_book(
                _get(norm, "bookname", "title", "name"),
                _get(norm, "bookid", "id", "isbn"),
                _get(norm, "auth", "author"),
                _get(norm, "category") or None,
                _get(norm, "publisher") or None,
                _get(norm, "publishtime", "publishdate", "publicationdate") or None,
                _get(norm, "numstorage", "stock", "quantity") or "0",
            )
            if ok:
                ok_count += 1
            else:
                failures.append(msg)
        if not records:
            return False, "No records found in the file."
        log_operation("import", "admin", f"books from {path}: {ok_count} ok")
        return True, _summary("book", ok_count, failures)

    def import_users(self, path):
        records, error = self._load_records(path)
        if error:
            return False, error
        ok_count, failures = 0, []
        for raw in records:
            norm = _normalise(raw)
            is_admin = _get(norm, "isadmin", "admin").lower() in ("1", "true", "yes", "y")
            ok, msg = user_service.create_user(
                _get(norm, "studentid", "id"),
                _get(norm, "name"),
                _get(norm, "password"),
                _get(norm, "tel", "contact", "phone") or None,
                is_admin,
                operator="import",
            )
            if ok:
                ok_count += 1
            else:
                failures.append(msg)
        if not records:
            return False, "No records found in the file."
        log_operation("import", "admin", f"users from {path}: {ok_count} ok")
        return True, _summary("user", ok_count, failures)


def _summary(kind, ok_count, failures) -> str:
    text = f"Import finished: {ok_count} {kind}(s) imported, {len(failures)} failed."
    if failures:
        text += " First errors: " + " | ".join(failures[:3])
    return text


data_io_service = DataIOService()
