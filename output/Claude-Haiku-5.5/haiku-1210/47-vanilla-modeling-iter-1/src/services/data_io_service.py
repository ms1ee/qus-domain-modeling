"""Batch import and export of users and books (JSON and CSV)."""
import csv
import json
import os
import re
import sqlite3
from datetime import datetime

from config.settings import EXPORT_DIR, ensure_directories
from services.auth_service import auth_service
from services.book_service import book_service
from services.user_service import user_service
from utils.database import db_manager
from utils.encrypt import encryptor
from utils.logger import log_error, log_operation
from utils.validators import validator

BOOK_EXPORT_COLUMNS = ["BookName", "BookId", "Auth", "Category", "Publisher", "PublishTime",
                       "NumStorage", "NumCanBorrow", "NumBookinged"]
USER_EXPORT_COLUMNS = ["StudentId", "Name", "Password", "IsAdmin", "tel", "CreateTime", "UpdateTime"]

BOOK_ALIASES = {
    "bookname": "book_name", "title": "book_name",
    "bookid": "book_id", "id": "book_id",
    "auth": "auth", "author": "auth",
    "category": "category",
    "publisher": "publisher",
    "publishtime": "publish_time", "publishdate": "publish_time",
    "numstorage": "num_storage", "stock": "num_storage", "quantity": "num_storage",
}
USER_ALIASES = {
    "studentid": "student_id", "sid": "student_id",
    "name": "name",
    "password": "password",
    "tel": "tel", "contact": "tel",
    "isadmin": "is_admin", "admin": "is_admin",
}


def _normalize(record, aliases):
    result = {}
    for key, value in record.items():
        if key is None:
            continue
        target = aliases.get(re.sub(r"[^a-z0-9]", "", str(key).lower()))
        if target:
            result[target] = value
    return result


def _is_md5(text):
    return bool(re.fullmatch(r"[0-9a-fA-F]{32}", text or ""))


def _export_path(prefix, extension):
    ensure_directories()
    return os.path.join(EXPORT_DIR, f"{prefix}_{datetime.now():%Y%m%d_%H%M%S}.{extension}")


class DataIOService:
    @staticmethod
    def _write(path, writer):
        try:
            directory = os.path.dirname(os.path.abspath(path))
            os.makedirs(directory, exist_ok=True)
            with open(path, "w", encoding="utf-8", newline="") as handle:
                writer(handle)
            return True, path
        except OSError as exc:
            log_error("export_write", str(exc))
            return False, f"Cannot write file: {exc}"

    @staticmethod
    def _read_records(path):
        lower = path.lower()
        if lower.endswith(".json"):
            with open(path, "r", encoding="utf-8") as handle:
                data = json.load(handle)
            if isinstance(data, dict):
                lists = [value for value in data.values() if isinstance(value, list)]
                data = lists[0] if lists else []
            if not isinstance(data, list):
                raise ValueError("JSON file must contain a list of records.")
            return [item for item in data if isinstance(item, dict)]
        if lower.endswith(".csv"):
            with open(path, "r", encoding="utf-8-sig", newline="") as handle:
                return list(csv.DictReader(handle))
        raise ValueError("Unsupported file type. Use .json or .csv.")

    def export_users_csv(self, path=None):
        """Export user accounts to CSV. Returns (success, path_or_message)."""
        target = path or _export_path("users", "csv")
        users = user_service.get_all_users()

        def writer(handle):
            dict_writer = csv.DictWriter(handle, fieldnames=USER_EXPORT_COLUMNS, extrasaction="ignore")
            dict_writer.writeheader()
            for user in users:
                dict_writer.writerow(user)

        ok, result = self._write(target, writer)
        if ok:
            log_operation("export_users", auth_service.actor_id(), f"exported {len(users)} users to {result}")
        return ok, result

    def export_books_json(self, path=None):
        """Export book data to JSON. Returns (success, path_or_message)."""
        target = path or _export_path("books", "json")
        books = book_service.get_all_books()
        records = [{col: book.get(col) for col in BOOK_EXPORT_COLUMNS} for book in books]

        def writer(handle):
            json.dump(records, handle, ensure_ascii=False, indent=2)

        ok, result = self._write(target, writer)
        if ok:
            log_operation("export_books", auth_service.actor_id(), f"exported {len(records)} books to {result}")
        return ok, result

    def export_books_csv(self, path=None):
        """Export book data to CSV. Returns (success, path_or_message)."""
        target = path or _export_path("books", "csv")
        books = book_service.get_all_books()

        def writer(handle):
            dict_writer = csv.DictWriter(handle, fieldnames=BOOK_EXPORT_COLUMNS, extrasaction="ignore")
            dict_writer.writeheader()
            for book in books:
                dict_writer.writerow(book)

        ok, result = self._write(target, writer)
        if ok:
            log_operation("export_books", auth_service.actor_id(), f"exported {len(books)} books to {result}")
        return ok, result

    def import_books(self, path):
        """Import books from a JSON or CSV file. Returns (success, message)."""
        try:
            records = self._read_records(path)
        except (OSError, ValueError, csv.Error) as exc:
            log_error("import_books", str(exc))
            return False, f"Cannot read file: {exc}"
        added = skipped = failed = 0
        for raw in records:
            rec = _normalize(raw, BOOK_ALIASES)
            stock = rec.get("num_storage")
            stock = "0" if stock in (None, "") else str(stock).strip()
            ok, msg = book_service.add_book(
                str(rec.get("book_name") or ""),
                str(rec.get("book_id") or ""),
                str(rec.get("auth") or ""),
                str(rec.get("category") or "") or None,
                str(rec.get("publisher") or "") or None,
                str(rec.get("publish_time") or "") or None,
                stock,
            )
            if ok:
                added += 1
            elif "already exists" in msg:
                skipped += 1
            else:
                failed += 1
        log_operation("import_books", auth_service.actor_id(), f"{added} added, {skipped} skipped, {failed} failed")
        return True, f"Import finished: {added} added, {skipped} skipped (duplicate IDs), {failed} failed."

    def import_users(self, path):
        """Import users from a JSON or CSV file. Passwords may be plaintext or 32-char MD5 hashes."""
        try:
            records = self._read_records(path)
        except (OSError, ValueError, csv.Error) as exc:
            log_error("import_users", str(exc))
            return False, f"Cannot read file: {exc}"
        added = skipped = failed = 0
        for raw in records:
            rec = _normalize(raw, USER_ALIASES)
            sid = str(rec.get("student_id") or "").strip()
            name = str(rec.get("name") or "").strip()
            password = str(rec.get("password") or "")
            tel = str(rec.get("tel") or "").strip() or None
            is_admin = 1 if str(rec.get("is_admin") or "0").strip().lower() in ("1", "true", "yes", "y") else 0
            if not validator.validate_student_id(sid)[0] or not validator.validate_name(name)[0]:
                failed += 1
                continue
            if tel is not None and not validator.validate_tel(tel)[0]:
                failed += 1
                continue
            if _is_md5(password):
                hashed = password.lower()
            elif validator.validate_password(password)[0]:
                hashed = encryptor.md5_hash(password)
            else:
                failed += 1
                continue
            if user_service.get_user_by_id(sid) is not None:
                skipped += 1
                continue
            now = user_service_now()
            try:
                db_manager.execute_update(
                    "INSERT INTO user (StudentId, Name, Password, IsAdmin, tel, CreateTime, UpdateTime) "
                    "VALUES (?, ?, ?, ?, ?, ?, ?)",
                    (sid, name, hashed, is_admin, tel, now, now),
                )
                added += 1
            except sqlite3.Error as exc:
                log_error("import_users", str(exc))
                failed += 1
        log_operation("import_users", auth_service.actor_id(), f"{added} added, {skipped} skipped, {failed} failed")
        return True, f"Import finished: {added} added, {skipped} skipped (existing IDs), {failed} failed."


def user_service_now():
    return datetime.now().strftime("%Y-%m-%d %H:%M:%S")


data_io_service = DataIOService()
