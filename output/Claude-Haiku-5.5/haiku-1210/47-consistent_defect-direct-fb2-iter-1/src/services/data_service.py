"""Import and export of user and book data (JSON and CSV)."""
import csv
import json
import os
import re

from config.settings import FILE_PATHS
from services.book_service import book_service
from services.context import current_actor
from services.user_service import user_service
from utils.logger import log_error, log_operation


def _norm_key(key):
    return re.sub(r"[^a-z0-9]", "", str(key).lower())


def _pick(record, *names):
    for name in names:
        value = record.get(name)
        if value is not None and str(value).strip() != "":
            return str(value).strip()
    return ""


class DataService:
    @staticmethod
    def _ensure_parent(path):
        os.makedirs(os.path.dirname(os.path.abspath(path)), exist_ok=True)

    @staticmethod
    def _load_records(path):
        lower = path.lower()
        if lower.endswith(".json"):
            with open(path, encoding="utf-8") as handle:
                data = json.load(handle)
            if isinstance(data, dict):
                for key in ("records", "data", "users", "books"):
                    if isinstance(data.get(key), list):
                        data = data[key]
                        break
            if not isinstance(data, list):
                raise ValueError("JSON must contain a list of records.")
            return [{_norm_key(k): v for k, v in item.items()} for item in data if isinstance(item, dict)]
        if lower.endswith(".csv"):
            with open(path, newline="", encoding="utf-8-sig") as handle:
                reader = csv.DictReader(handle)
                return [{_norm_key(k): v for k, v in row.items() if k is not None} for row in reader]
        raise ValueError("Unsupported file type. Use a .json or .csv file.")

    def _safe_load(self, path):
        try:
            return self._load_records(path), ""
        except FileNotFoundError:
            return None, f"File not found: {path}"
        except PermissionError:
            return None, f"Permission denied: {path}"
        except (OSError, UnicodeDecodeError) as exc:
            return None, f"Cannot read file: {exc}"
        except (ValueError, csv.Error) as exc:
            return None, f"Invalid file format: {exc}"

    # ----- export -----
    def export_users_csv(self, path=None):
        path = path or os.path.join(FILE_PATHS["export_dir"], "users_export.csv")
        users = user_service.get_all_users()
        try:
            self._ensure_parent(path)
            with open(path, "w", newline="", encoding="utf-8") as handle:
                writer = csv.writer(handle)
                writer.writerow(["StudentId", "Name", "IsAdmin", "tel", "CreateTime"])
                for user in users:
                    writer.writerow([user["StudentId"], user["Name"], user["IsAdmin"],
                                     user["tel"] or "", user["CreateTime"] or ""])
        except OSError as exc:
            log_error("export users", f"{path}: {exc}")
            return False, f"Export failed: {exc}"
        log_operation("export users", current_actor(), f"{len(users)} users to {path}")
        return True, f"Exported {len(users)} users to {path}"

    def export_books_json(self, path=None):
        path = path or os.path.join(FILE_PATHS["export_dir"], "books_export.json")
        books = book_service.get_all_books()
        try:
            self._ensure_parent(path)
            with open(path, "w", encoding="utf-8") as handle:
                json.dump(books, handle, ensure_ascii=False, indent=2, default=str)
        except OSError as exc:
            log_error("export books", f"{path}: {exc}")
            return False, f"Export failed: {exc}"
        log_operation("export books", current_actor(), f"{len(books)} books to {path}")
        return True, f"Exported {len(books)} books to {path}"

    # ----- import -----
    def import_users(self, path):
        records, error = self._safe_load(path)
        if records is None:
            log_error("import users", error)
            return False, error
        added, failures = 0, []
        for index, record in enumerate(records, start=1):
            ok, message = user_service.register_user(
                _pick(record, "studentid", "id", "sid"),
                _pick(record, "name", "username"),
                _pick(record, "password", "pwd"),
                _pick(record, "tel", "contact", "phone", "email") or None)
            if ok:
                added += 1
            else:
                failures.append(f"record {index}: {message}")
        summary = f"Imported {added} of {len(records)} users."
        if failures:
            summary += " Failed: " + "; ".join(failures[:5]) + (" ..." if len(failures) > 5 else "")
        log_operation("import users", current_actor(), summary)
        return True, summary

    def import_books(self, path):
        records, error = self._safe_load(path)
        if records is None:
            log_error("import books", error)
            return False, error
        added, failures = 0, []
        for index, record in enumerate(records, start=1):
            ok, message = book_service.add_book(
                book_name=_pick(record, "bookname", "title", "name"),
                book_id=_pick(record, "bookid", "id", "isbn"),
                auth=_pick(record, "auth", "author"),
                category=_pick(record, "category") or None,
                publisher=_pick(record, "publisher") or None,
                publish_time=_pick(record, "publishtime", "publishdate", "pubtime") or None,
                num_storage=_pick(record, "numstorage", "stock", "quantity") or 0)
            if ok:
                added += 1
            else:
                failures.append(f"record {index}: {message}")
        summary = f"Imported {added} of {len(records)} books."
        if failures:
            summary += " Failed: " + "; ".join(failures[:5]) + (" ..." if len(failures) > 5 else "")
        log_operation("import books", current_actor(), summary)
        return True, summary


data_service = DataService()
