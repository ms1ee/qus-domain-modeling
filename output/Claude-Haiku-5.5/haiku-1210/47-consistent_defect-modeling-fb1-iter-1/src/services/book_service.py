"""Book catalogue management: CRUD, multi-condition search and inventory fields."""
import sqlite3

from utils.database import DB_ERROR_MESSAGE, db_manager, fetch_one, fetch_scalar, safe_db
from utils.logger import log_operation
from utils.validators import validator

_UPDATABLE = {
    "book_name": "BookName",
    "auth": "Auth",
    "category": "Category",
    "publisher": "Publisher",
    "publish_time": "PublishTime",
    "num_storage": "NumStorage",
}


def _validate_field(key, value):
    checks = {
        "book_name": validator.validate_book_name,
        "auth": validator.validate_author,
        "category": validator.validate_category,
        "publisher": validator.validate_publisher,
        "publish_time": validator.validate_optional_date,
        "num_storage": validator.validate_stock,
    }
    return checks[key](value)


def _clean(key, value):
    if key == "num_storage":
        return int(str(value).strip())
    text = "" if value is None else str(value).strip()
    if key in ("category", "publisher", "publish_time"):
        return text or None
    return text


def _like_escape(text):
    return text.replace("\\", "\\\\").replace("%", "\\%").replace("_", "\\_")


class BookService:
    @safe_db(lambda: (False, DB_ERROR_MESSAGE))
    def add_book(self, book_name, book_id, auth, category=None, publisher=None,
                 publish_time=None, num_storage=0):
        values = {"book_name": book_name, "auth": auth, "category": category,
                  "publisher": publisher, "publish_time": publish_time, "num_storage": num_storage}
        for key, value in values.items():
            ok, err = _validate_field(key, value)
            if not ok:
                return False, err
        ok, err = validator.validate_book_id(book_id)
        if not ok:
            return False, err
        bid = str(book_id).strip()
        stock = int(str(num_storage).strip())
        title = _clean("book_name", book_name)
        row = (title, bid, _clean("auth", auth), _clean("category", category),
               _clean("publisher", publisher), _clean("publish_time", publish_time), stock, stock)
        try:
            with db_manager.transaction() as conn:
                if fetch_one(conn, "SELECT BookId FROM book WHERE BookId = ?", (bid,)):
                    return False, f"A book with ID {bid} already exists."
                conn.execute(
                    "INSERT INTO book (BookName, BookId, Auth, Category, Publisher, PublishTime, "
                    "NumStorage, NumCanBorrow, NumBookinged) VALUES (?, ?, ?, ?, ?, ?, ?, ?, 0)",
                    row)
        except sqlite3.IntegrityError:
            return False, f"A book with ID {bid} already exists."
        log_operation("ADD_BOOK", None, f"Added book {bid} '{title}' with {stock} copies")
        return True, f"Book '{title}' (ID: {bid}) added successfully with {stock} copies."

    @safe_db(lambda: None)
    def get_book_by_id(self, book_id):
        bid = str(book_id or "").strip()
        if not bid:
            return None
        rows = db_manager.execute_query("SELECT * FROM book WHERE BookId = ?", (bid,))
        return rows[0] if rows else None

    @safe_db(lambda: [])
    def list_books(self):
        return db_manager.execute_query("SELECT * FROM book ORDER BY BookName, BookId")

    @safe_db(lambda: 0)
    def count_books(self):
        return db_manager.execute_query("SELECT COUNT(*) AS c FROM book")[0]["c"]

    @safe_db(lambda: [])
    def search_books(self, title=None, author=None, category=None, book_id=None, publisher=None):
        """Multi-condition search. Conditions combine with AND; omitted conditions are ignored."""
        clauses, params = [], []
        if title:
            clauses.append("BookName LIKE ? ESCAPE '\\'")
            params.append(f"%{_like_escape(str(title).strip())}%")
        if author:
            clauses.append("Auth = ?")
            params.append(str(author).strip())
        if category:
            clauses.append("Category = ?")
            params.append(str(category).strip())
        if book_id:
            clauses.append("BookId = ?")
            params.append(str(book_id).strip())
        if publisher:
            clauses.append("Publisher = ?")
            params.append(str(publisher).strip())
        sql = "SELECT * FROM book"
        if clauses:
            sql += " WHERE " + " AND ".join(clauses)
        sql += " ORDER BY BookName, BookId"
        return db_manager.execute_query(sql, params)

    @safe_db(lambda: (False, DB_ERROR_MESSAGE))
    def update_book(self, book_id, **changes):
        """Update one or more fields. Keyword names: book_name, auth, category, publisher, publish_time, num_storage.

        num_storage is the total number of copies; copies currently on loan are excluded from the shelf stock.
        """
        bid = str(book_id or "").strip()
        if not changes:
            return False, "No changes were specified."
        unknown = set(changes) - set(_UPDATABLE)
        if unknown:
            return False, f"Unknown field(s): {', '.join(sorted(unknown))}."
        for key, value in changes.items():
            ok, err = _validate_field(key, value)
            if not ok:
                return False, err
        with db_manager.transaction() as conn:
            book = fetch_one(conn, "SELECT * FROM book WHERE BookId = ?", (bid,))
            if book is None:
                return False, "Book not found."
            assignments, params = [], []
            for key, value in changes.items():
                if key == "num_storage":
                    total = _clean(key, value)
                    loans = fetch_scalar(
                        conn, "SELECT COUNT(*) FROM user_book WHERE BookId = ? AND BorrowState = 1", (bid,))
                    shelf = total - int(loans)
                    if shelf < 0:
                        return False, f"Total stock cannot be lower than the {loans} copy(ies) currently on loan."
                    if shelf < int(book["NumBookinged"]) and int(book["NumBookinged"]) > total:
                        return False, "Total stock cannot be lower than the number of current reservations."
                    assignments += ["NumStorage = ?", "NumCanBorrow = ?"]
                    params += [shelf, shelf]
                else:
                    assignments.append(f"{_UPDATABLE[key]} = ?")
                    params.append(_clean(key, value))
            assignments.append("UpdateTime = CURRENT_TIMESTAMP")
            conn.execute(f"UPDATE book SET {', '.join(assignments)} WHERE BookId = ?", (*params, bid))
        log_operation("UPDATE_BOOK", None, f"Updated book {bid}: {', '.join(changes)}")
        return True, f"Book {bid} updated successfully. Modification confirmed."

    @safe_db(lambda: (False, DB_ERROR_MESSAGE))
    def delete_book(self, book_id):
        bid = str(book_id or "").strip()
        with db_manager.transaction() as conn:
            book = fetch_one(conn, "SELECT BookName FROM book WHERE BookId = ?", (bid,))
            if book is None:
                return False, "Book not found."
            records = fetch_one(conn, "SELECT COUNT(*) AS c FROM user_book WHERE BookId = ?", (bid,))
            if records and records["c"]:
                return False, "This book has circulation records and cannot be deleted."
            conn.execute("DELETE FROM book WHERE BookId = ?", (bid,))
        log_operation("DELETE_BOOK", None, f"Deleted book {bid} '{book['BookName']}'")
        return True, f"Book '{book['BookName']}' (ID: {bid}) deleted."

    @safe_db(lambda: None)
    def get_book_status(self, book_id):
        """Return book details with current loans, reservation queue and total circulation count."""
        book = self.get_book_by_id(book_id)
        if book is None:
            return None
        bid = book["BookId"]
        loans = db_manager.execute_query(
            "SELECT StudentId, BorrowTime FROM user_book WHERE BookId = ? AND BorrowState = 1 "
            "ORDER BY BorrowTime, Id", (bid,))
        queue = db_manager.execute_query(
            "SELECT StudentId, BookingState AS QueueNumber FROM user_book "
            "WHERE BookId = ? AND BookingState > 0 AND BorrowState = 0 ORDER BY BookingState", (bid,))
        total = db_manager.execute_query(
            "SELECT COUNT(*) AS c FROM user_book WHERE BookId = ? AND BookingState = 0", (bid,))[0]["c"]
        return {"book": book, "loans": loans, "queue": queue, "total_circulations": total}


book_service = BookService()
