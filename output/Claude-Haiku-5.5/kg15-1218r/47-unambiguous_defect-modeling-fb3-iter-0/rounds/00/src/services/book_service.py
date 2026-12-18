"""Book catalogue service: CRUD, multi-condition search and status queries."""

from config.settings import LOAN_PERIOD_DAYS
from models.book import Book
from services.auth_service import auth_service
from services.borrow_service import count_book_loans
from utils.database import DatabaseError, db_manager
from utils.dates import add_days, is_overdue
from utils.logger import log_operation
from utils.validators import validator


def _clean(value):
    return "" if value is None else str(value).strip()


def _clean_optional(value):
    return _clean(value) or None


def _escape_like(text):
    return text.replace("\\", "\\\\").replace("%", "\\%").replace("_", "\\_")


def _actor():
    return auth_service.current_student_id() or "system"


class BookService:
    def add_book(self, book_name, book_id, auth, category=None, publisher=None,
                 publish_time=None, num_storage=0):
        name = _clean(book_name)
        bid = _clean(book_id)
        author = _clean(auth)
        cat = _clean_optional(category)
        pub = _clean_optional(publisher)
        pub_time = _clean_optional(publish_time)
        stock_text = "0" if num_storage is None or str(num_storage).strip() == "" else str(num_storage).strip()

        checks = (
            validator.validate_book_title(name),
            validator.validate_book_id(bid),
            validator.validate_author(author),
            validator.validate_category(cat),
            validator.validate_publisher(pub),
            validator.validate_optional_date(pub_time),
            validator.validate_non_negative_int(stock_text, "Stock quantity"),
        )
        for ok, error in checks:
            if not ok:
                return False, error
        stock = int(stock_text)

        try:
            with db_manager.transaction() as conn:
                if db_manager.tx_query(conn, "SELECT BookId FROM book WHERE BookId = ?", (bid,)):
                    return False, f"Book ID {bid} already exists. Use the update function to change its information."
                db_manager.tx_update(
                    conn,
                    "INSERT INTO book (BookName, BookId, Auth, Category, Publisher, PublishTime, "
                    "NumStorage, NumCanBorrow, NumBookinged) VALUES (?, ?, ?, ?, ?, ?, ?, ?, 0)",
                    (name, bid, author, cat, pub, pub_time, stock, stock),
                )
        except DatabaseError as exc:
            return False, str(exc)

        log_operation("ADD_BOOK", _actor(), f"{bid} '{name}' copies={stock}")
        return True, f"Book '{name}' (ID {bid}) was added successfully with {stock} copies."

    def update_book(self, book_id, book_name=None, auth=None, category=None, publisher=None,
                    publish_time=None, num_storage=None):
        bid = _clean(book_id)
        ok, error = validator.validate_book_id(bid)
        if not ok:
            return False, error

        changes = {}
        if book_name is not None:
            ok, error = validator.validate_book_title(book_name)
            if not ok:
                return False, error
            changes["BookName"] = _clean(book_name)
        if auth is not None:
            ok, error = validator.validate_author(auth)
            if not ok:
                return False, error
            changes["Auth"] = _clean(auth)
        if category is not None:
            ok, error = validator.validate_category(category)
            if not ok:
                return False, error
            changes["Category"] = _clean_optional(category)
        if publisher is not None:
            ok, error = validator.validate_publisher(publisher)
            if not ok:
                return False, error
            changes["Publisher"] = _clean_optional(publisher)
        if publish_time is not None:
            ok, error = validator.validate_optional_date(publish_time)
            if not ok:
                return False, error
            changes["PublishTime"] = _clean_optional(publish_time)

        new_stock = None
        if num_storage is not None:
            text = _clean(num_storage)
            ok, error = validator.validate_non_negative_int(text, "Stock quantity")
            if not ok:
                return False, error
            new_stock = int(text)

        if not changes and new_stock is None:
            return False, "No changes were specified."

        try:
            with db_manager.transaction() as conn:
                rows = db_manager.tx_query(conn, "SELECT * FROM book WHERE BookId = ?", (bid,))
                if not rows:
                    return False, f"Book {bid} was not found."
                book = Book.from_row(rows[0])
                if new_stock is not None:
                    delta = new_stock - book.num_storage
                    new_available = book.num_can_borrow + delta
                    if new_available < 0:
                        return False, (
                            f"Stock cannot go below the {book.num_can_borrow} copy/copies "
                            "currently on the shelf."
                        )
                    loans = count_book_loans(conn, bid)
                    if book.num_booking > new_stock + loans:
                        return False, (
                            f"Stock cannot be set to {new_stock}: the {book.num_booking} reservation(s) "
                            "would exceed the total number of copies."
                        )
                    changes["NumStorage"] = new_stock
                    changes["NumCanBorrow"] = new_available

                assignments = ", ".join(f"{column} = ?" for column in changes)
                values = tuple(changes.values()) + (bid,)
                db_manager.tx_update(
                    conn,
                    f"UPDATE book SET {assignments}, UpdateTime = CURRENT_TIMESTAMP WHERE BookId = ?",
                    values,
                )
        except DatabaseError as exc:
            return False, str(exc)

        log_operation("UPDATE_BOOK", _actor(), f"{bid} changed: {', '.join(changes)}")
        return True, f"Book {bid} was updated successfully. Changed fields: {', '.join(changes)}."

    def delete_book(self, book_id):
        bid = _clean(book_id)
        ok, error = validator.validate_book_id(bid)
        if not ok:
            return False, error
        try:
            with db_manager.transaction() as conn:
                rows = db_manager.tx_query(conn, "SELECT * FROM book WHERE BookId = ?", (bid,))
                if not rows:
                    return False, f"Book {bid} was not found."
                book = Book.from_row(rows[0])
                loans = count_book_loans(conn, bid)
                if loans:
                    return False, f"'{book.book_name}' cannot be deleted: {loans} copy/copies are on loan."
                if book.num_booking > 0:
                    return False, (
                        f"'{book.book_name}' cannot be deleted: it has {book.num_booking} active reservation(s)."
                    )
                db_manager.tx_update(conn, "DELETE FROM user_book WHERE BookId = ?", (bid,))
                db_manager.tx_update(conn, "DELETE FROM book WHERE BookId = ?", (bid,))
        except DatabaseError as exc:
            return False, str(exc)
        log_operation("DELETE_BOOK", _actor(), f"{bid} '{book.book_name}' deleted")
        return True, f"Book '{book.book_name}' (ID {bid}) has been deleted."

    def get_book_by_id(self, book_id):
        bid = _clean(book_id)
        if not bid:
            return None
        try:
            rows = db_manager.execute_query("SELECT * FROM book WHERE BookId = ?", (bid,))
        except DatabaseError:
            return None
        return Book.from_row(rows[0]) if rows else None

    def get_all_books(self):
        return self.search_books()

    def search_books(self, title=None, author=None, category=None, book_id=None, publisher=None):
        """Multi-condition search. Title is a fuzzy match; other fields are exact matches."""
        conditions = []
        params = []
        if _clean(title):
            conditions.append("BookName LIKE ? ESCAPE '\\'")
            params.append(f"%{_escape_like(_clean(title))}%")
        if _clean(author):
            conditions.append("Auth = ?")
            params.append(_clean(author))
        if _clean(category):
            conditions.append("Category = ?")
            params.append(_clean(category))
        if _clean(book_id):
            conditions.append("BookId = ?")
            params.append(_clean(book_id))
        if _clean(publisher):
            conditions.append("Publisher = ?")
            params.append(_clean(publisher))

        sql = "SELECT * FROM book"
        if conditions:
            sql += " WHERE " + " AND ".join(conditions)
        sql += " ORDER BY BookName, BookId"
        try:
            rows = db_manager.execute_query(sql, tuple(params))
        except DatabaseError:
            return []
        return [Book.from_row(row) for row in rows]

    def get_book_status(self, book_id):
        """Detailed book information with current loans, reservation queue and borrow count."""
        book = self.get_book_by_id(book_id)
        if book is None:
            return None
        bid = book.book_id
        loans = db_manager.execute_query(
            "SELECT StudentId AS student_id, BorrowTime AS borrow_time FROM user_book "
            "WHERE BookId = ? AND BorrowState = 1 ORDER BY BorrowTime",
            (bid,),
        )
        for loan in loans:
            loan["due_date"] = add_days(loan["borrow_time"], LOAN_PERIOD_DAYS)
            loan["overdue"] = is_overdue(loan["borrow_time"])
        queue = db_manager.execute_query(
            "SELECT StudentId AS student_id, BookingState AS position FROM user_book "
            "WHERE BookId = ? AND BookingState > 0 ORDER BY BookingState",
            (bid,),
        )
        count_rows = db_manager.execute_query(
            "SELECT COUNT(*) AS c FROM circulation_log WHERE BookId = ? AND Action = 'BORROW'",
            (bid,),
        )
        total_borrows = int(count_rows[0]["c"]) if count_rows else 0
        return {"book": book, "loans": loans, "reservations": queue, "total_borrows": total_borrows}


book_service = BookService()
