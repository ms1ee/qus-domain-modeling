"""Book management: CRUD, multi-condition search, inventory checks, and batch import/export."""
import sqlite3

from config.settings import LOW_STOCK_THRESHOLD
from services.auth_service import auth_service
from utils.database import db_manager
from utils.errors import BusinessError
from utils.file_io import default_export_path, load_records, write_json
from utils.logger import log_error, log_operation
from utils.validators import validator


def _text(value):
    if value is None:
        return None
    return str(value).strip()


def _pick(record, *keys):
    for key in keys:
        value = record.get(key)
        if value is not None and value != "":
            return value
    return None


def _require(result):
    ok, message = result
    if not ok:
        raise BusinessError(message)


def _operator():
    return auth_service.current_student_id() or "system"


class BookService:
    def get_book_by_id(self, book_id):
        bid = _text(book_id)
        if not bid:
            return None
        rows = db_manager.execute_query("SELECT * FROM book WHERE BookId = ?", (bid,))
        return rows[0] if rows else None

    def get_all_books(self):
        return db_manager.execute_query("SELECT * FROM book ORDER BY BookId")

    def count_books(self):
        return db_manager.fetch_scalar("SELECT COUNT(*) FROM book")

    def add_book(self, book_name, book_id, auth, category=None, publisher=None,
                 publish_time=None, num_storage=0):
        name = _text(book_name) or ""
        bid = _text(book_id) or ""
        author = _text(auth) or ""
        category = _text(category) or None
        publisher = _text(publisher) or None
        publish_time = _text(publish_time) or None
        stock_text = "0" if num_storage is None or _text(num_storage) == "" else _text(num_storage)

        checks = [
            validator.validate_book_name(name),
            validator.validate_book_id(bid),
            validator.validate_author(author),
            validator.validate_stock(stock_text),
        ]
        if category is not None:
            checks.append(validator.validate_category(category))
        if publisher is not None:
            checks.append(validator.validate_publisher(publisher))
        if publish_time is not None:
            checks.append(validator.validate_publish_time(publish_time))
        for ok, message in checks:
            if not ok:
                return False, message

        if self.get_book_by_id(bid) is not None:
            return False, f"Book ID '{bid}' already exists."

        stock = int(stock_text)
        ok = db_manager.execute_update(
            "INSERT INTO book (BookName, BookId, Auth, Category, Publisher, PublishTime, "
            "NumStorage, NumCanBorrow, NumBookinged) VALUES (?, ?, ?, ?, ?, ?, ?, ?, 0)",
            (name, bid, author, category, publisher, publish_time, stock, stock),
        )
        if not ok:
            return False, "Book could not be added due to a database error."
        log_operation("add_book", _operator(), f"book={bid} title={name} stock={stock}")
        return True, f"Book '{name}' (ID: {bid}) added successfully with {stock} copies."

    def update_book(self, book_id, book_name=None, auth=None, category=None,
                    publisher=None, publish_time=None, num_storage=None):
        """Update book fields. None means 'unchanged'; an empty string clears optional fields."""
        bid = _text(book_id) or ""
        updates = {}
        try:
            with db_manager.transaction() as conn:
                row = conn.execute("SELECT * FROM book WHERE BookId = ?", (bid,)).fetchone()
                if row is None:
                    raise BusinessError("Book not found.")
                if book_name is not None:
                    value = _text(book_name)
                    _require(validator.validate_book_name(value))
                    updates["BookName"] = value
                if auth is not None:
                    value = _text(auth)
                    _require(validator.validate_author(value))
                    updates["Auth"] = value
                if category is not None:
                    value = _text(category)
                    if value:
                        _require(validator.validate_category(value))
                    updates["Category"] = value or None
                if publisher is not None:
                    value = _text(publisher)
                    if value:
                        _require(validator.validate_publisher(value))
                    updates["Publisher"] = value or None
                if publish_time is not None:
                    value = _text(publish_time)
                    _require(validator.validate_publish_time(value))
                    updates["PublishTime"] = value or None
                if num_storage is not None:
                    stock_text = _text(num_storage)
                    _require(validator.validate_stock(stock_text))
                    new_total = int(stock_text)
                    on_loan = row["NumStorage"] - row["NumCanBorrow"]
                    if new_total < on_loan:
                        raise BusinessError(f"Stock cannot be lower than the number of copies on loan ({on_loan}).")
                    if new_total < row["NumBookinged"]:
                        raise BusinessError(f"Stock cannot be lower than the reservation count ({row['NumBookinged']}).")
                    updates["NumStorage"] = new_total
                    updates["NumCanBorrow"] = new_total - on_loan
                if not updates:
                    raise BusinessError("No changes were provided.")
                assignments = ", ".join(f"{column} = ?" for column in updates)
                conn.execute(
                    f"UPDATE book SET {assignments}, UpdateTime = CURRENT_TIMESTAMP WHERE BookId = ?",
                    (*updates.values(), bid),
                )
        except BusinessError as exc:
            return False, str(exc)
        except sqlite3.Error as exc:
            log_error("update_book", str(exc))
            return False, "Update failed due to a database error."
        log_operation("update_book", _operator(), f"book={bid} fields={','.join(updates.keys())}")
        return True, f"Book '{bid}' modified successfully. Changes have been saved."

    def delete_book(self, book_id):
        book = self.get_book_by_id(book_id)
        if book is None:
            return False, "Book not found."
        bid = book["BookId"]
        active = db_manager.fetch_scalar(
            "SELECT COUNT(*) FROM user_book WHERE BookId = ? AND (BorrowState = 1 OR BookingState > 0)",
            (bid,),
        )
        if active > 0:
            return False, "This book has active loans or reservations and cannot be deleted."
        if not db_manager.execute_update("DELETE FROM book WHERE BookId = ?", (bid,)):
            return False, "Deletion failed due to a database error."
        log_operation("delete_book", _operator(), f"book={bid} title={book['BookName']}")
        return True, f"Book '{book['BookName']}' (ID: {bid}) was deleted."

    def search_books(self, title=None, author=None, category=None, book_id=None, publisher=None):
        """Multi-condition search. Title is a fuzzy match; other fields are exact. Conditions use AND."""
        conditions, params = [], []
        keyword = _text(title)
        if keyword:
            escaped = keyword.replace("\\", "\\\\").replace("%", "\\%").replace("_", "\\_")
            conditions.append(r"BookName LIKE ? ESCAPE '\'")
            params.append(f"%{escaped}%")
        for column, value in (("Auth", author), ("Category", category),
                              ("BookId", book_id), ("Publisher", publisher)):
            value = _text(value)
            if value:
                conditions.append(f"{column} = ?")
                params.append(value)
        sql = "SELECT * FROM book"
        if conditions:
            sql += " WHERE " + " AND ".join(conditions)
        sql += " ORDER BY BookName"
        return db_manager.execute_query(sql, params)

    def get_low_stock_books(self, threshold=LOW_STOCK_THRESHOLD):
        return db_manager.execute_query(
            "SELECT BookId, BookName, NumStorage FROM book WHERE NumStorage < ? ORDER BY NumStorage, BookName",
            (threshold,),
        )

    def get_category_counts(self):
        return db_manager.execute_query(
            "SELECT COALESCE(Category, 'Uncategorized') AS Category, COUNT(*) AS BookCount "
            "FROM book GROUP BY COALESCE(Category, 'Uncategorized') ORDER BY BookCount DESC"
        )

    def export_books_json(self, file_path=None):
        """Export all book data as JSON. Returns the file path, or None on failure."""
        path = file_path or default_export_path("books", "json")
        if write_json(self.get_all_books(), path):
            log_operation("export_books", _operator(), f"file={path}")
            return path
        return None

    def import_books(self, file_path):
        """Import books from JSON or CSV using add_book validation. Returns (success, summary)."""
        records, info = load_records(file_path)
        if records is None:
            return False, info
        added, issues = 0, []
        for index, record in enumerate(records, start=1):
            ok, message = self.add_book(
                book_name=_pick(record, "BookName", "book_name", "title"),
                book_id=_pick(record, "BookId", "book_id", "id"),
                auth=_pick(record, "Auth", "author", "auth"),
                category=_pick(record, "Category", "category"),
                publisher=_pick(record, "Publisher", "publisher"),
                publish_time=_pick(record, "PublishTime", "publish_time"),
                num_storage=_pick(record, "NumStorage", "num_storage", "stock"),
            )
            if ok:
                added += 1
            else:
                issues.append(f"record {index}: {message}")
        log_operation("import_books", _operator(), f"file={file_path} added={added} skipped={len(issues)}")
        summary = f"Import finished: {added} book(s) added, {len(issues)} skipped."
        if issues:
            summary += " Issues: " + "; ".join(issues[:3])
        return added > 0, summary


book_service = BookService()
