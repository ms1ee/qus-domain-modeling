"""Batch import and export of user and book data in JSON and CSV formats."""
import csv
import json
import os
import re
from datetime import datetime

from config.settings import EXPORT_DIR
from services.book_service import book_service
from services.common import current_actor, guarded
from services.user_service import user_service
from utils.database import db_manager
from utils.logger import log_error, log_operation

USER_FIELDS = ["student_id", "name", "is_admin", "tel", "create_time"]
BOOK_FIELDS = ["book_name", "book_id", "author", "category", "publisher", "publish_time",
               "num_storage", "num_can_borrow", "num_booked"]

USER_KEYS = {"studentid": "student_id", "name": "name", "password": "password", "tel": "tel",
             "contact": "tel", "isadmin": "is_admin", "admin": "is_admin"}
BOOK_KEYS = {"bookname": "book_name", "title": "book_name", "bookid": "book_id", "auth": "author",
             "author": "author", "category": "category", "publisher": "publisher",
             "publishtime": "publish_time", "numstorage": "num_storage", "stock": "num_storage"}


def _to_bool(value):
    return str(value or "").strip().lower() in ("1", "true", "yes", "y", "admin", "administrator")


class ImportExportService:
    @staticmethod
    def _target(path, name, default_ext):
        if not path:
            return os.path.join(EXPORT_DIR, f"{name}_{datetime.now():%Y%m%d_%H%M%S}.{default_ext}")
        ext = os.path.splitext(path)[1].lower()
        if ext not in (".csv", ".json"):
            path = f"{path}.{default_ext}"
        return path

    @staticmethod
    def _write(path, records, fields):
        os.makedirs(os.path.dirname(os.path.abspath(path)), exist_ok=True)
        if os.path.splitext(path)[1].lower() == ".csv":
            with open(path, "w", encoding="utf-8", newline="") as handle:
                writer = csv.DictWriter(handle, fieldnames=fields)
                writer.writeheader()
                for record in records:
                    writer.writerow({field: record.get(field, "") for field in fields})
        else:
            with open(path, "w", encoding="utf-8") as handle:
                json.dump([{field: record.get(field) for field in fields} for record in records],
                          handle, ensure_ascii=False, indent=2)

    @staticmethod
    def _read(path, keymap):
        """Return (records, error_message). records is None when the file cannot be used."""
        if not path:
            return None, "No file path was provided."
        ext = os.path.splitext(path)[1].lower()
        try:
            if ext == ".json":
                with open(path, encoding="utf-8") as handle:
                    raw = json.load(handle)
                if isinstance(raw, dict):
                    lists = [value for value in raw.values() if isinstance(value, list)]
                    raw = lists[0] if lists else None
            elif ext == ".csv":
                with open(path, encoding="utf-8-sig", newline="") as handle:
                    raw = list(csv.DictReader(handle))
            else:
                return None, "Unsupported file type. Use a .json or .csv file."
        except FileNotFoundError:
            return None, f"File not found: {path}"
        except PermissionError:
            return None, "Permission denied while reading the file."
        except (OSError, ValueError) as exc:
            log_error("file import", f"{type(exc).__name__}: {exc}")
            return None, "The file could not be parsed. Please check its format."
        if not isinstance(raw, list):
            return None, "The file must contain a list of records."
        records = []
        for item in raw:
            if not isinstance(item, dict):
                continue
            record = {}
            for key, value in item.items():
                mapped = keymap.get(re.sub(r"[^a-z]", "", str(key).lower()))
                if mapped:
                    record[mapped] = None if value is None else str(value).strip()
            records.append(record)
        return records, ""

    @staticmethod
    def _summary(kind, imported, failures):
        text = f"Imported {imported} {kind}(s); {len(failures)} record(s) failed."
        for line in failures[:5]:
            text += f"\n  - {line}"
        if len(failures) > 5:
            text += f"\n  ... and {len(failures) - 5} more"
        return text

    @guarded("result")
    def export_users(self, path=None):
        target = self._target(path, "users", "csv")
        rows = db_manager.execute_query("SELECT StudentId, Name, IsAdmin, tel, CreateTime FROM user "
                                        "ORDER BY StudentId")
        records = [{"student_id": r["StudentId"], "name": r["Name"], "is_admin": r["IsAdmin"],
                    "tel": r["tel"] or "", "create_time": r["CreateTime"] or ""} for r in rows]
        self._write(target, records, USER_FIELDS)
        log_operation("data export", current_actor(), f"exported {len(records)} users to {target}")
        return True, f"Exported {len(records)} user(s) (passwords excluded) to {target}."

    @guarded("result")
    def export_books(self, path=None):
        target = self._target(path, "books", "json")
        rows = db_manager.execute_query(
            "SELECT BookName, BookId, Auth, Category, Publisher, PublishTime, NumStorage, "
            "NumCanBorrow, NumBookinged FROM book ORDER BY BookId"
        )
        records = [{
            "book_name": r["BookName"], "book_id": r["BookId"], "author": r["Auth"],
            "category": r["Category"] or "", "publisher": r["Publisher"] or "",
            "publish_time": r["PublishTime"] or "", "num_storage": r["NumStorage"],
            "num_can_borrow": r["NumCanBorrow"], "num_booked": r["NumBookinged"],
        } for r in rows]
        self._write(target, records, BOOK_FIELDS)
        log_operation("data export", current_actor(), f"exported {len(records)} books to {target}")
        return True, f"Exported {len(records)} book(s) to {target}."

    @guarded("result")
    def import_users(self, path):
        records, error = self._read(path, USER_KEYS)
        if records is None:
            return False, error
        imported, failures = 0, []
        for index, record in enumerate(records, start=1):
            ok, msg = user_service.add_user(
                record.get("student_id", ""),
                record.get("name", ""),
                record.get("password", ""),
                tel=record.get("tel"),
                is_admin=_to_bool(record.get("is_admin")),
            )
            if ok:
                imported += 1
            else:
                failures.append(f"record {index}: {msg}")
        log_operation("data import", current_actor(), f"users imported={imported} failed={len(failures)}")
        return True, self._summary("user", imported, failures)

    @guarded("result")
    def import_books(self, path):
        records, error = self._read(path, BOOK_KEYS)
        if records is None:
            return False, error
        imported, failures = 0, []
        for index, record in enumerate(records, start=1):
            ok, msg = book_service.add_book(
                book_name=record.get("book_name", ""),
                book_id=record.get("book_id", ""),
                auth=record.get("author", ""),
                category=record.get("category"),
                publisher=record.get("publisher"),
                publish_time=record.get("publish_time") or None,
                num_storage=record.get("num_storage") or 0,
            )
            if ok:
                imported += 1
            else:
                failures.append(f"record {index}: {msg}")
        log_operation("data import", current_actor(), f"books imported={imported} failed={len(failures)}")
        return True, self._summary("book", imported, failures)


import_export_service = ImportExportService()
