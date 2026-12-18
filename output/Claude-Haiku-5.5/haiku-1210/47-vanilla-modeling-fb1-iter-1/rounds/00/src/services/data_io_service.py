"""JSON / CSV import and export of users and books."""
import csv
import json
import os

from services.book_service import book_service
from services.user_service import user_service
from utils.database import DatabaseError, db_manager
from utils.logger import log_error, log_operation

BOOK_EXPORT_QUERY = ("SELECT BookName, BookId, Auth, Category, Publisher, PublishTime, NumStorage, "
                     "NumCanBorrow, NumBookinged FROM book ORDER BY BookId")
BOOK_EXPORT_FIELDS = ["BookName", "BookId", "Auth", "Category", "Publisher", "PublishTime",
                      "NumStorage", "NumCanBorrow", "NumBookinged"]
USER_EXPORT_FIELDS = ["StudentId", "Name", "IsAdmin", "tel", "CreateTime"]


def _ensure_parent(path):
    directory = os.path.dirname(os.path.abspath(path))
    os.makedirs(directory, exist_ok=True)


def _pick(record, *keys):
    for key in keys:
        value = record.get(key)
        if value is not None and str(value).strip() != "":
            return str(value).strip()
    return ""


class DataIOService:
    def export_users_csv(self, path) -> bool:
        """Export users (without password hashes) to CSV."""
        try:
            rows = db_manager.execute_query(
                "SELECT StudentId, Name, IsAdmin, tel, CreateTime FROM user ORDER BY StudentId")
            _ensure_parent(path)
            with open(path, "w", newline="", encoding="utf-8-sig") as handle:
                writer = csv.DictWriter(handle, fieldnames=USER_EXPORT_FIELDS)
                writer.writeheader()
                for row in rows:
                    writer.writerow({key: row.get(key) for key in USER_EXPORT_FIELDS})
            log_operation("EXPORT_USERS", "admin", f"Exported users to {path}")
            return True
        except (OSError, DatabaseError, csv.Error) as exc:
            log_error("export_users_csv", str(exc))
            return False

    def _export_books(self, path, as_json):
        try:
            rows = db_manager.execute_query(BOOK_EXPORT_QUERY)
            _ensure_parent(path)
            with open(path, "w", newline="", encoding="utf-8-sig") as handle:
                if as_json:
                    json.dump(rows, handle, ensure_ascii=False, indent=2)
                else:
                    writer = csv.DictWriter(handle, fieldnames=BOOK_EXPORT_FIELDS)
                    writer.writeheader()
                    for row in rows:
                        writer.writerow({key: row.get(key) for key in BOOK_EXPORT_FIELDS})
            log_operation("EXPORT_BOOKS", "admin", f"Exported {len(rows)} books to {path}")
            return True
        except (OSError, DatabaseError, csv.Error, TypeError, ValueError) as exc:
            log_error("export_books", str(exc))
            return False

    def export_books_json(self, path) -> bool:
        return self._export_books(path, as_json=True)

    def export_books_csv(self, path) -> bool:
        return self._export_books(path, as_json=False)

    def _read_records(self, path):
        """Read records from a JSON or CSV file. Returns a list of dicts or None."""
        try:
            extension = os.path.splitext(path)[1].lower()
            with open(path, "r", encoding="utf-8-sig", newline="") as handle:
                if extension == ".json":
                    data = json.load(handle)
                    if isinstance(data, dict):
                        for value in data.values():
                            if isinstance(value, list):
                                data = value
                                break
                        else:
                            data = [data]
                    if not isinstance(data, list):
                        raise ValueError("JSON file must contain a list of records.")
                    return [item for item in data if isinstance(item, dict)]
                if extension == ".csv":
                    return list(csv.DictReader(handle))
            log_error("read_records", f"unsupported file type: {path}")
            return None
        except (OSError, ValueError, csv.Error) as exc:
            log_error("read_records", f"{path}: {exc}")
            return None

    def import_books(self, path):
        """Import books from JSON/CSV. Returns (added, skipped) or None on file errors."""
        records = self._read_records(path)
        if records is None:
            return None
        added = skipped = 0
        for record in records:
            stock_text = _pick(record, "NumStorage", "numStorage", "stock") or "0"
            try:
                stock = int(stock_text)
            except ValueError:
                skipped += 1
                continue
            ok, _msg = book_service.add_book(
                _pick(record, "BookName", "bookName", "title"),
                _pick(record, "BookId", "bookId"),
                _pick(record, "Auth", "author"),
                _pick(record, "Category", "category") or None,
                _pick(record, "Publisher", "publisher") or None,
                _pick(record, "PublishTime", "publishTime", "publish_time") or None,
                stock,
            )
            if ok:
                added += 1
            else:
                skipped += 1
        log_operation("IMPORT_BOOKS", "admin", f"file={path} added={added} skipped={skipped}")
        return added, skipped

    def import_users(self, path):
        """Import users from JSON/CSV (plaintext passwords are hashed). Returns (added, skipped) or None."""
        records = self._read_records(path)
        if records is None:
            return None
        added = skipped = 0
        for record in records:
            ok, _msg = user_service.register_user(
                _pick(record, "StudentId", "studentId", "student_id"),
                _pick(record, "Name", "name"),
                _pick(record, "Password", "password"),
                _pick(record, "tel", "Tel", "contact") or None,
            )
            if not ok:
                skipped += 1
                continue
            added += 1
            if _pick(record, "IsAdmin", "isAdmin").lower() in ("1", "true", "yes"):
                user_service.set_admin(_pick(record, "StudentId", "studentId", "student_id"), True)
        log_operation("IMPORT_USERS", "admin", f"file={path} added={added} skipped={skipped}")
        return added, skipped


data_io_service = DataIOService()
