"""Book catalogue services: CRUD, multi-condition search, statistics and import/export."""
import csv

from services import io_utils
from services.auth_service import auth_service
from utils.database import DatabaseError, TransactionAbort, db_manager, fetch_one
from utils.logger import log_error, log_operation
from utils.validators import validator

BOOK_COLUMNS = (
    "BookName, BookId, Auth, Category, Publisher, PublishTime, "
    "NumStorage, NumCanBorrow, NumBookinged, CreateTime, UpdateTime"
)
BOOK_EXPORT_FIELDS = [
    "BookName", "BookId", "Auth", "Category", "Publisher", "PublishTime",
    "NumStorage", "NumCanBorrow", "NumBookinged",
]


def _clean(value):
    return None if value is None else str(value).strip()


def _escape_like(text):
    return text.replace("\\", "\\\\").replace("%", "\\%").replace("_", "\\_")


class BookService:
    """Book CRUD, search and batch import/export."""

    @staticmethod
    def _query(sql, params=()):
        try:
            return db_manager.execute_query(sql, params)
        except DatabaseError:
            return []

    @staticmethod
    def _validate_fields(book_name, book_id, auth, category, publisher, publish_time):
        checks = (
            validator.validate_book_name(book_name),
            validator.validate_book_id(book_id),
            validator.validate_author(auth),
            validator.validate_category(category or ""),
            validator.validate_publisher(publisher or ""),
            validator.validate_date(publish_time) if publish_time else (True, ""),
        )
        for ok, message in checks:
            if not ok:
                return False, message
        return True, ""

    def get_book_by_id(self, book_id):
        """Return the book record for an exact book ID, or None."""
        rows = self._query(f"SELECT {BOOK_COLUMNS} FROM book WHERE BookId = ?", (_clean(book_id) or "",))
        return rows[0] if rows else None

    def get_all_books(self):
        """Return all books ordered by title."""
        return self._query(f"SELECT {BOOK_COLUMNS} FROM book ORDER BY BookName, BookId")

    def add_book(self, book_name, book_id, auth, category=None, publisher=None, publish_time=None, num_storage=0):
        """Add a book with all 7 data items. Existing book IDs are rejected."""
        book_name = _clean(book_name) or ""
        book_id = _clean(book_id) or ""
        auth = _clean(auth) or ""
        category = _clean(category) or None
        publisher = _clean(publisher) or None
        publish_time = _clean(publish_time) or None
        ok, message = self._validate_fields(book_name, book_id, auth, category, publisher, publish_time)
        if not ok:
            return False, message
        stock_raw = 0 if num_storage in (None, "") else num_storage
        ok, message = validator.validate_non_negative_int(stock_raw)
        if not ok:
            return False, message
        stock = int(stock_raw)
        try:
            with db_manager.transaction() as cursor:
                if fetch_one(cursor, "SELECT BookId FROM book WHERE BookId = ?", (book_id,)):
                    raise TransactionAbort(f"Book ID '{book_id}' already exists. Use update to change its details.")
                cursor.execute(
                    "INSERT INTO book (BookName, BookId, Auth, Category, Publisher, PublishTime, "
                    "NumStorage, NumCanBorrow, NumBookinged) VALUES (?, ?, ?, ?, ?, ?, ?, ?, 0)",
                    (book_name, book_id, auth, category, publisher, publish_time, stock, stock),
                )
        except TransactionAbort as exc:
            return False, str(exc)
        except DatabaseError:
            return False, "Could not add the book because of a database error."
        log_operation("add_book", auth_service.current_actor(), f"book_id={book_id} stock={stock}")
        return True, f"Book '{book_name}' (ID: {book_id}) added with {stock} copies."

    def update_book(self, book_id, book_name=None, auth=None, category=None, publisher=None,
                    publish_time=None, num_storage=None):
        """Update book fields. None keeps a field; an empty string clears an optional field."""
        book_id = _clean(book_id) or ""
        updates = {}
        if book_name is not None:
            ok, message = validator.validate_book_name(book_name)
            if not ok:
                return False, message
            updates["BookName"] = _clean(book_name)
        if auth is not None:
            ok, message = validator.validate_author(auth)
            if not ok:
                return False, message
            updates["Auth"] = _clean(auth)
        if category is not None:
            ok, message = validator.validate_category(category)
            if not ok:
                return False, message
            updates["Category"] = _clean(category) or None
        if publisher is not None:
            ok, message = validator.validate_publisher(publisher)
            if not ok:
                return False, message
            updates["Publisher"] = _clean(publisher) or None
        if publish_time is not None:
            text = _clean(publish_time)
            if text:
                ok, message = validator.validate_date(text)
                if not ok:
                    return False, message
            updates["PublishTime"] = text or None
        new_stock = None
        if num_storage is not None:
            ok, message = validator.validate_non_negative_int(num_storage)
            if not ok:
                return False, message
            new_stock = int(num_storage)
        if not updates and new_stock is None:
            return False, "No changes were specified."
        try:
            with db_manager.transaction() as cursor:
                row = fetch_one(cursor, "SELECT NumStorage, NumCanBorrow FROM book WHERE BookId = ?", (book_id,))
                if row is None:
                    raise TransactionAbort(f"Book ID '{book_id}' was not found.")
                if new_stock is not None:
                    delta = new_stock - int(row["NumStorage"] or 0)
                    new_available = int(row["NumCanBorrow"] or 0) + delta
                    if new_available < 0:
                        raise TransactionAbort(
                            f"Stock cannot be reduced to {new_stock}: too many copies are on loan."
                        )
                    updates["NumStorage"] = new_stock
                    updates["NumCanBorrow"] = new_available
                assignments = ", ".join(f"{column} = ?" for column in updates)
                cursor.execute(
                    f"UPDATE book SET {assignments}, UpdateTime = CURRENT_TIMESTAMP WHERE BookId = ?",
                    (*updates.values(), book_id),
                )
        except TransactionAbort as exc:
            return False, str(exc)
        except DatabaseError:
            return False, "Update failed because of a database error."
        log_operation("update_book", auth_service.current_actor(), f"book_id={book_id} fields={list(updates)}")
        return True, f"Book '{book_id}' updated successfully. Changed: {', '.join(updates)}."

    def delete_book(self, book_id):
        """Delete a book. Refused while it has active loans or reservations."""
        book_id = _clean(book_id) or ""
        try:
            with db_manager.transaction() as cursor:
                if fetch_one(cursor, "SELECT BookId FROM book WHERE BookId = ?", (book_id,)) is None:
                    raise TransactionAbort(f"Book ID '{book_id}' was not found.")
                busy = fetch_one(
                    cursor,
                    "SELECT COUNT(*) AS cnt FROM user_book WHERE BookId = ? "
                    "AND (BorrowState = 1 OR BookingState > 0)",
                    (book_id,),
                )
                if int(busy["cnt"]) > 0:
                    raise TransactionAbort("This book has active loans or reservations and cannot be deleted.")
                cursor.execute("DELETE FROM user_book WHERE BookId = ?", (book_id,))
                cursor.execute("DELETE FROM book WHERE BookId = ?", (book_id,))
        except TransactionAbort as exc:
            return False, str(exc)
        except DatabaseError:
            return False, "Deletion failed because of a database error."
        log_operation("delete_book", auth_service.current_actor(), f"book_id={book_id}")
        return True, f"Book '{book_id}' has been deleted."

    def search_books(self, title=None, author=None, category=None, book_id=None, publisher=None):
        """Multi-condition search. Title is a fuzzy match; other fields are exact matches.

        Criteria left as None or blank are ignored. With no criteria, all books are returned.
        """
        conditions, params = [], []
        title = _clean(title)
        if title:
            conditions.append("BookName LIKE ? ESCAPE '\\'")
            params.append(f"%{_escape_like(title)}%")
        for column, value in (("Auth", author), ("Category", category), ("BookId", book_id), ("Publisher", publisher)):
            value = _clean(value)
            if value:
                conditions.append(f"{column} = ?")
                params.append(value)
        where = (" WHERE " + " AND ".join(conditions)) if conditions else ""
        return self._query(f"SELECT {BOOK_COLUMNS} FROM book{where} ORDER BY BookName, BookId", params)

    def search_by_title(self, keyword):
        return self.search_books(title=keyword)

    def search_by_author(self, author):
        return self.search_books(author=author)

    def search_by_category(self, category):
        return self.search_books(category=category)

    def search_by_book_id(self, book_id):
        return self.search_books(book_id=book_id)

    def search_by_publisher(self, publisher):
        return self.search_books(publisher=publisher)

    def get_circulation_frequency(self):
        """Return every book with its circulation count, sorted by frequency (descending)."""
        return self._query(
            "SELECT b.BookId, b.BookName, COUNT(ub.StudentId) AS Frequency FROM book b "
            "LEFT JOIN user_book ub ON ub.BookId = b.BookId "
            "AND (ub.BorrowState = 1 OR ub.ReturnTime IS NOT NULL) "
            "GROUP BY b.BookId, b.BookName ORDER BY Frequency DESC, b.BookName"
        )

    def export_books(self, path):
        """Export all books to a .json or .csv file."""
        fmt = io_utils.detect_format(path)
        if fmt is None:
            return False, "Unsupported file type. Use a .json or .csv file name."
        rows = self._query(f"SELECT {BOOK_COLUMNS} FROM book ORDER BY BookId")
        try:
            count = io_utils.write_records(path, rows, BOOK_EXPORT_FIELDS, fmt)
        except OSError as exc:
            log_error("export_books", f"{path}: {exc}")
            return False, f"Cannot write the file: {exc.strerror or exc}"
        log_operation("export_books", auth_service.current_actor(), f"{count} records to {path}")
        return True, f"Exported {count} book record(s) to {path}."

    def import_books(self, path):
        """Import books from a .json or .csv file. Existing book IDs are skipped."""
        try:
            records = io_utils.read_records(path)
        except (OSError, ValueError, csv.Error) as exc:
            log_error("import_books", f"{path}: {exc}")
            return False, f"Cannot read the file: {exc}"
        added, errors = 0, []
        for index, record in enumerate(records, start=1):
            ok, message = self.add_book(
                book_name=io_utils.pick_field(record, "BookName", "book_name", "title") or "",
                book_id=io_utils.pick_field(record, "BookId", "book_id", "isbn", "id") or "",
                auth=io_utils.pick_field(record, "Auth", "author", "auth") or "",
                category=io_utils.pick_field(record, "Category", "category"),
                publisher=io_utils.pick_field(record, "Publisher", "publisher"),
                publish_time=io_utils.pick_field(record, "PublishTime", "publish_time", "publication_time"),
                num_storage=io_utils.pick_field(record, "NumStorage", "num_storage", "stock") or "0",
            )
            if ok:
                added += 1
            else:
                errors.append(f"Record {index}: {message}")
        return True, io_utils.summarize_import("book(s)", added, errors)


book_service = BookService()
