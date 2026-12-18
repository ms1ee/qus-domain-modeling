"""Batch import and export of user and book data (JSON and CSV)."""

import csv
import json
import os
import re
from datetime import datetime

from config import settings
from services.book_service import book_service
from services.user_service import user_service
from utils.logger import log_error, log_operation


def _normalize_key(key):
    return re.sub(r"[\s_\-]", "", str(key)).lower()


def _pick(normalized, *names):
    for name in names:
        value = normalized.get(name)
        if value is not None and str(value).strip() != "":
            return str(value).strip()
    return None


class DataIOService:
    """Exports users to CSV and books to JSON; imports both formats."""

    def _timestamp(self):
        return datetime.now().strftime("%Y%m%d_%H%M%S")

    def _default_path(self, prefix, extension):
        return os.path.join(settings.EXPORT_DIR, f"{prefix}_{self._timestamp()}.{extension}")

    def export_users_csv(self, output_path=None):
        """Export user data (without password hashes) as CSV. Returns path or None."""
        path = output_path or self._default_path("users", "csv")
        try:
            users = user_service.get_all_users()
            os.makedirs(os.path.dirname(os.path.abspath(path)), exist_ok=True)
            with open(path, "w", newline="", encoding="utf-8-sig") as handle:
                writer = csv.writer(handle)
                writer.writerow(["StudentId", "Name", "IsAdmin", "Tel", "CreateTime"])
                for user in users:
                    writer.writerow([user.student_id, user.name, user.is_admin, user.tel or "", user.create_time or ""])
        except OSError as exc:
            log_error("export_users_csv", str(exc))
            return None
        log_operation("export_users", None, f"exported {len(users)} users to {path}")
        return path

    def export_books_json(self, output_path=None):
        """Export book data as JSON. Returns path or None."""
        path = output_path or self._default_path("books", "json")
        try:
            books = book_service.get_all_books()
            records = [book.to_dict() for book in books]
            os.makedirs(os.path.dirname(os.path.abspath(path)), exist_ok=True)
            with open(path, "w", encoding="utf-8") as handle:
                json.dump(records, handle, ensure_ascii=False, indent=2)
        except OSError as exc:
            log_error("export_books_json", str(exc))
            return None
        log_operation("export_books", None, f"exported {len(records)} books to {path}")
        return path

    def _load_records(self, file_path):
        if not file_path:
            return None, "No file path was provided."
        extension = os.path.splitext(file_path)[1].lower()
        try:
            if extension == ".json":
                with open(file_path, "r", encoding="utf-8-sig") as handle:
                    data = json.load(handle)
                if isinstance(data, dict):
                    lists = [value for value in data.values() if isinstance(value, list)]
                    data = lists[0] if lists else []
                records = data
            elif extension == ".csv":
                with open(file_path, "r", encoding="utf-8-sig", newline="") as handle:
                    records = list(csv.DictReader(handle))
            else:
                return None, "Unsupported file type. Use a .json or .csv file."
        except FileNotFoundError:
            return None, "File not found. Check the path and try again."
        except PermissionError:
            return None, "Permission denied while reading the file."
        except json.JSONDecodeError as exc:
            return None, f"Invalid JSON format (line {exc.lineno})."
        except (UnicodeDecodeError, csv.Error):
            return None, "The file could not be parsed. Check its encoding and format."
        except OSError:
            return None, "The file could not be read."
        if not isinstance(records, list) or not all(isinstance(item, dict) for item in records):
            return None, "The file must contain a list of records."
        return records, None

    def import_books(self, file_path):
        """Import books from JSON or CSV. Returns (bool all_ok, str summary)."""
        records, error = self._load_records(file_path)
        if error:
            return False, error
        added = 0
        failed = []
        for index, record in enumerate(records, start=1):
            norm = {_normalize_key(key): value for key, value in record.items()}
            ok, msg = book_service.add_book(
                book_name=_pick(norm, "bookname", "title") or "",
                book_id=_pick(norm, "bookid", "id", "isbn") or "",
                auth=_pick(norm, "auth", "author") or "",
                category=_pick(norm, "category"),
                publisher=_pick(norm, "publisher"),
                publish_time=_pick(norm, "publishtime", "publicationdate"),
                num_storage=_pick(norm, "numstorage", "stock", "quantity") or "0",
            )
            if ok:
                added += 1
            else:
                failed.append(f"record {index}: {msg}")
        summary = f"Import finished: {added} added, {len(failed)} failed."
        if failed:
            summary += " First issues: " + "; ".join(failed[:3])
        log_operation("import_books", None, f"{file_path}: {added} added, {len(failed)} failed")
        return not failed, summary

    def import_users(self, file_path):
        """Import users from JSON or CSV (password in plain text; stored as MD5)."""
        records, error = self._load_records(file_path)
        if error:
            return False, error
        added = 0
        failed = []
        for index, record in enumerate(records, start=1):
            norm = {_normalize_key(key): value for key, value in record.items()}
            flag = (_pick(norm, "isadmin", "admin") or "0").lower()
            ok, msg = user_service.create_user(
                student_id=_pick(norm, "studentid", "id") or "",
                name=_pick(norm, "name") or "",
                password=_pick(norm, "password") or "",
                tel=_pick(norm, "tel", "contact"),
                is_admin=1 if flag in ("1", "true", "yes", "y") else 0,
            )
            if ok:
                added += 1
            else:
                failed.append(f"record {index}: {msg}")
        summary = f"Import finished: {added} added, {len(failed)} failed."
        if failed:
            summary += " First issues: " + "; ".join(failed[:3])
        log_operation("import_users", None, f"{file_path}: {added} added, {len(failed)} failed")
        return not failed, summary


data_io_service = DataIOService()
