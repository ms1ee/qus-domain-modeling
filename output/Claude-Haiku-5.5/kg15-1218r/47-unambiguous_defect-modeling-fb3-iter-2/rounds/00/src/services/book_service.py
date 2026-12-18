"""Book inventory management: CRUD, multi-condition search and status queries."""
import sqlite3

from models.book import Book
from services.auth_service import auth_service
from utils.database import BusinessError, db_manager
from utils.logger import log_error, log_operation
from utils.validators import validator

DB_ERROR_MESSAGE = "A database error occurred. Please try again later."


def _clean(value):
    if value is None:
        return None
    text = str(value).strip()
    return text or None


class BookService:
    def add_book(self, book_name, book_id, auth, category=None, publisher=None,
                 publish_time=None, num_storage=0):
        name = _clean(book_name)
        bid = _clean(book_id)
        author = _clean(auth)
        cat = _clean(category)
        pub = _clean(publisher)
        pub_time = _clean(publish_time)
        stock_text = _clean(num_storage) or "0"
        checks = [
            validator.validate_book_name(name or ""),
            validator.validate_book_id(bid or ""),
            validator.validate_author(author or ""),
            validator.validate_optional_text(cat, 10, "Category"),
            validator.validate_optional_text(pub, 30, "Publisher"),
            validator.validate_optional_date(pub_time),
            validator.validate_stock(stock_text),
        ]
        for ok, msg in checks:
            if not ok:
                return False, msg
        stock = int(stock_text)
        if self.get_book_by_id(bid) is not None:
            return False, (f"Book ID '{bid}' already exists. Use 'Update book information' "
                           "to change its details or stock.")
        try:
            db_manager.execute_update(
                "INSERT INTO book (BookName, BookId, Auth, Category, Publisher, PublishTime, "
                "NumStorage, NumCanBorrow, NumBookinged) VALUES (?, ?, ?, ?, ?, ?, ?, ?, 0)",
                (name, bid, author, cat, pub, pub_time, stock, stock),
            )
        except sqlite3.IntegrityError:
            return False, f"Book ID '{bid}' already exists."
        except sqlite3.Error as exc:
            log_error("add_book", str(exc))
            return False, DB_ERROR_MESSAGE
        log_operation("ADD_BOOK", auth_service.current_student_id(), f"book={bid} stock={stock}")
        return True, f"Book '{name}' ({bid}) added with {stock} copy(ies)."

    def get_book_by_id(self, book_id):
        bid = _clean(book_id)
        if bid is None:
            return None
        rows = db_manager.execute_query("SELECT * FROM book WHERE BookId = ?", (bid,))
        return Book.from_row(rows[0]) if rows else None

    def get_all_books(self):
        rows = db_manager.execute_query("SELECT * FROM book ORDER BY BookId")
        return [Book.from_row(row) for row in rows]

    def count_books(self):
        return db_manager.execute_query("SELECT COUNT(*) AS c FROM book")[0]["c"]

    def search_books(self, title=None, author=None, category=None, publisher=None, book_id=None):
        """Multi-condition search; supplied conditions are combined with AND."""
        conditions, params = [], []
        t = _clean(title)
        if t:
            conditions.append("instr(lower(BookName), lower(?)) > 0")  # fuzzy title match
            params.append(t)
        for column, value in (("Auth", author), ("Category", category),
                              ("Publisher", publisher), ("BookId", book_id)):
            v = _clean(value)
            if v:
                conditions.append(f"{column} = ?")  # exact match
                params.append(v)
        if not conditions:
            return []
        sql = "SELECT * FROM book WHERE " + " AND ".join(conditions) + " ORDER BY BookName"
        return [Book.from_row(row) for row in db_manager.execute_query(sql, params)]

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

    def update_book(self, book_id, book_name=None, auth=None, category=None, publisher=None,
                    publish_time=None, num_storage=None):
        bid = _clean(book_id)
        if bid is None or self.get_book_by_id(bid) is None:
            return False, "Book not found."
        updates = {}
        checks = []
        if book_name is not None:
            checks.append(validator.validate_book_name(_clean(book_name) or ""))
            updates["BookName"] = _clean(book_name)
        if auth is not None:
            checks.append(validator.validate_author(_clean(auth) or ""))
            updates["Auth"] = _clean(auth)
        if category is not None:
            checks.append(validator.validate_optional_text(_clean(category), 10, "Category"))
            updates["Category"] = _clean(category)
        if publisher is not None:
            checks.append(validator.validate_optional_text(_clean(publisher), 30, "Publisher"))
            updates["Publisher"] = _clean(publisher)
        if publish_time is not None:
            checks.append(validator.validate_optional_date(_clean(publish_time)))
            updates["PublishTime"] = _clean(publish_time)
        if num_storage is not None:
            checks.append(validator.validate_stock(str(num_storage).strip()))
        for ok, msg in checks:
            if not ok:
                return False, msg
        stock = int(str(num_storage).strip()) if num_storage is not None else None
        if not updates and stock is None:
            return False, "No changes were provided."
        try:
            with db_manager.transaction() as conn:
                row = conn.execute(
                    "SELECT NumStorage, NumCanBorrow, NumBookinged FROM book WHERE BookId = ?", (bid,)
                ).fetchone()
                if row is None:
                    raise BusinessError("Book not found.")
                if stock is not None:
                    on_loan = row["NumStorage"] - row["NumCanBorrow"]
                    if stock < on_loan:
                        raise BusinessError(f"Stock cannot be lower than the {on_loan} copy(ies) currently on loan.")
                    if stock < row["NumBookinged"]:
                        raise BusinessError(f"Stock cannot be lower than the {row['NumBookinged']} pending reservation(s).")
                    updates["NumStorage"] = stock
                    updates["NumCanBorrow"] = stock - on_loan
                set_clause = ", ".join(f"{column} = ?" for column in updates)
                conn.execute(
                    f"UPDATE book SET {set_clause}, UpdateTime = CURRENT_TIMESTAMP WHERE BookId = ?",
                    [*updates.values(), bid],
                )
        except BusinessError as exc:
            return False, str(exc)
        except sqlite3.Error as exc:
            log_error("update_book", str(exc))
            return False, DB_ERROR_MESSAGE
        log_operation("UPDATE_BOOK", auth_service.current_student_id(),
                      f"book={bid} fields={','.join(updates)}")
        return True, f"Book '{bid}' updated successfully. Changes are saved."

    def delete_book(self, book_id):
        bid = _clean(book_id)
        if bid is None:
            return False, "Book ID cannot be empty."
        try:
            with db_manager.transaction() as conn:
                row = conn.execute(
                    "SELECT BookName, NumStorage, NumCanBorrow, NumBookinged FROM book WHERE BookId = ?",
                    (bid,),
                ).fetchone()
                if row is None:
                    raise BusinessError("Book not found.")
                if row["NumCanBorrow"] != row["NumStorage"]:
                    raise BusinessError("This book has copies on loan. It can be deleted only after all copies are returned.")
                if row["NumBookinged"] > 0:
                    raise BusinessError("This book has pending reservations and cannot be deleted.")
                conn.execute("DELETE FROM user_book WHERE BookId = ?", (bid,))
                conn.execute("DELETE FROM book WHERE BookId = ?", (bid,))
        except BusinessError as exc:
            return False, str(exc)
        except sqlite3.Error as exc:
            log_error("delete_book", str(exc))
            return False, DB_ERROR_MESSAGE
        log_operation("DELETE_BOOK", auth_service.current_student_id(), f"book={bid}")
        return True, f"Book '{bid}' has been deleted."

    def get_book_status(self, book_id):
        """Return book details, current borrowers and reservation queue; None if not found."""
        book = self.get_book_by_id(book_id)
        if book is None:
            return None
        bid = book.book_id
        borrowers = db_manager.execute_query(
            "SELECT StudentId, BorrowTime FROM user_book WHERE BookId = ? AND BorrowState = 1 "
            "ORDER BY BorrowTime", (bid,))
        queue = db_manager.execute_query(
            "SELECT StudentId, BookingState FROM user_book WHERE BookId = ? AND BookingState > 0 "
            "ORDER BY BookingState", (bid,))
        return {"book": book, "borrowers": borrowers, "queue": queue}


book_service = BookService()
