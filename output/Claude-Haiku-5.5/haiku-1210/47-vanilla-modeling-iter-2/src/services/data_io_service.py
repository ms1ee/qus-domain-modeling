"""Import and export of user and book data in JSON and CSV formats."""
import csv
import json
import os
import re

from services.book_service import book_service
from services.user_service import user_service
from utils.database import DatabaseError
from utils.logger import log_error, log_operation

BOOK_EXPORT_FIELDS = ["BookName", "BookId", "Auth", "Category", "Publisher", "PublishTime",
                      "NumStorage", "NumCanBorrow", "NumBookinged"]
USER_EXPORT_FIELDS = ["StudentId", "Name", "IsAdmin", "tel", "CreateTime"]


def _norm(key):
    return re.sub(r"[\s_\-]", "", str(key)).lower()


def _pick(record, *names):
    lookup = {_norm(k): v for k, v in record.items() if k is not None}
    for name in names:
        value = lookup.get(name)
        if value is not None:
            text = str(value).strip()
            if text:
                return text
    return None


def _ensure_parent(path):
    directory = os.path.dirname(os.path.abspath(path))
    os.makedirs(directory, exist_ok=True)


def _load_records(path):
    lower = path.lower()
    if lower.endswith(".json"):
        with open(path, "r", encoding="utf-8") as handle:
            data = json.load(handle)
        if isinstance(data, dict):
            found = None
            for value in data.values():
                if isinstance(value, list):
                    found = value
                    break
            if found is None:
                raise ValueError("JSON file must contain a list of records.")
            data = found
        if not isinstance(data, list):
            raise ValueError("JSON file must contain a list of records.")
        return [r for r in data if isinstance(r, dict)]
    if lower.endswith(".csv"):
        with open(path, "r", encoding="utf-8-sig", newline="") as handle:
            return list(csv.DictReader(handle))
    raise ValueError("Unsupported file type. Use a .json or .csv file.")


class DataIOService:
    def export_users_csv(self, path):
        """Export user accounts to CSV (password hashes are intentionally excluded)."""
        try:
            users = user_service.get_all_users()
            _ensure_parent(path)
            with open(path, "w", newline="", encoding="utf-8") as handle:
                writer = csv.writer(handle)
                writer.writerow(USER_EXPORT_FIELDS)
                for u in users:
                    writer.writerow([u.student_id, u.name, u.is_admin, u.tel or "", u.create_time or ""])
            log_operation("export_users", "system", f"users exported to {path}")
            return True
        except (OSError, DatabaseError) as exc:
            log_error("export_users", str(exc))
            return False

    def export_books_json(self, path):
        """Export book data to JSON."""
        try:
            books = book_service.get_all_books()
            payload = [
                {
                    "BookName": b.book_name, "BookId": b.book_id, "Auth": b.auth,
                    "Category": b.category, "Publisher": b.publisher, "PublishTime": b.publish_time,
                    "NumStorage": b.num_storage, "NumCanBorrow": b.num_can_borrow,
                    "NumBookinged": b.num_booking,
                }
                for b in books
            ]
            _ensure_parent(path)
            with open(path, "w", encoding="utf-8") as handle:
                json.dump(payload, handle, ensure_ascii=False, indent=2)
            log_operation("export_books", "system", f"books exported to {path}")
            return True
        except (OSError, DatabaseError) as exc:
            log_error("export_books", str(exc))
            return False

    def export_books_csv(self, path):
        """Export book data to CSV."""
        try:
            books = book_service.get_all_books()
            _ensure_parent(path)
            with open(path, "w", newline="", encoding="utf-8") as handle:
                writer = csv.writer(handle)
                writer.writerow(BOOK_EXPORT_FIELDS)
                for b in books:
                    writer.writerow([b.book_name, b.book_id, b.auth, b.category or "", b.publisher or "",
                                     b.publish_time or "", b.num_storage, b.num_can_borrow, b.num_booking])
            log_operation("export_books", "system", f"books exported to {path}")
            return True
        except (OSError, DatabaseError) as exc:
            log_error("export_books", str(exc))
            return False

    def import_books(self, path):
        """Import books from a JSON or CSV file. Returns (success, message)."""
        try:
            records = _load_records(path)
        except (OSError, ValueError, csv.Error) as exc:
            log_error("import_books", str(exc))
            return False, f"Cannot read the file: {exc}"

        added = skipped = failed = 0
        for rec in records:
            ok, msg = book_service.add_book(
                book_name=_pick(rec, "bookname", "title"),
                book_id=_pick(rec, "bookid", "id", "isbn"),
                auth=_pick(rec, "auth", "author"),
                category=_pick(rec, "category"),
                publisher=_pick(rec, "publisher"),
                publish_time=_pick(rec, "publishtime", "publicationtime", "publicationdate"),
                num_storage=_pick(rec, "numstorage", "stock") or 0,
            )
            if ok:
                added += 1
            elif "already exists" in msg:
                skipped += 1
            else:
                failed += 1
        log_operation("import_books", "system", f"added={added} skipped={skipped} failed={failed}")
        return True, f"Import finished: {added} added, {skipped} skipped (duplicate IDs), {failed} failed."

    def import_users(self, path):
        """Import user accounts from a JSON or CSV file. Passwords in the file are plain text and get hashed.
        Returns (success, message)."""
        try:
            records = _load_records(path)
        except (OSError, ValueError, csv.Error) as exc:
            log_error("import_users", str(exc))
            return False, f"Cannot read the file: {exc}"

        added = skipped = failed = 0
        for rec in records:
            sid = _pick(rec, "studentid", "id")
            name = _pick(rec, "name")
            password = _pick(rec, "password")
            if not sid or not name or not password:
                failed += 1
                continue
            ok, msg = user_service.register_user(sid, name, password, _pick(rec, "tel", "contact"))
            if not ok:
                if "already registered" in msg:
                    skipped += 1
                else:
                    failed += 1
                continue
            added += 1
            flag = (_pick(rec, "isadmin") or "0").lower()
            if flag in ("1", "true", "yes", "y"):
                user_service.set_permission(sid, True)
        log_operation("import_users", "system", f"added={added} skipped={skipped} failed={failed}")
        return True, f"Import finished: {added} added, {skipped} skipped (existing IDs), {failed} failed."


data_io_service = DataIOService()
