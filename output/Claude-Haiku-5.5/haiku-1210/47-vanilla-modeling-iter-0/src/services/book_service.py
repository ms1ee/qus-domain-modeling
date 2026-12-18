"""Book catalogue service: CRUD, multi-condition search and circulation status."""
from datetime import date

from models.entities import Book
from services.auth_service import auth_service
from services.errors import BusinessRuleError
from utils.database import db_manager, DatabaseError
from utils.logger import log_operation
from utils.validators import validator, clean_text

BOOK_COLUMNS = ("BookName, BookId, Auth, Category, Publisher, PublishTime, "
                "NumStorage, NumCanBorrow, NumBookinged, CreateTime, UpdateTime")


def _actor():
    user = auth_service.current_user
    return user.studentId if user else "system"


def _like_escape(text):
    return text.replace("\\", "\\\\").replace("%", "\\%").replace("_", "\\_")


def _parse_stock(value):
    """Return (stock_int, error_message). Empty values mean 0."""
    if value is None or (isinstance(value, str) and value.strip() == ""):
        return 0, None
    ok, message = validator.validate_stock_quantity(value)
    if not ok:
        return None, message
    return int(clean_text(value)), None


class BookService:
    """Business operations on books and their inventory."""

    def get_book_by_id(self, book_id):
        book_id = clean_text(book_id)
        if not book_id:
            return None
        rows = db_manager.execute_query(
            f"SELECT {BOOK_COLUMNS} FROM book WHERE BookId = ?", (book_id,))
        return Book.from_row(rows[0]) if rows else None

    def get_all_books(self):
        rows = db_manager.execute_query(f"SELECT {BOOK_COLUMNS} FROM book ORDER BY BookId")
        return [Book.from_row(row) for row in rows]

    def _search(self, where, params):
        rows = db_manager.execute_query(
            f"SELECT {BOOK_COLUMNS} FROM book WHERE {where} ORDER BY BookId", params)
        return [Book.from_row(row) for row in rows]

    def search_by_title(self, keyword):
        """Fuzzy match: every book whose title contains the keyword."""
        keyword = clean_text(keyword)
        if not keyword:
            return []
        return self._search("BookName LIKE ? ESCAPE '\\'", (f"%{_like_escape(keyword)}%",))

    def search_by_author(self, author):
        author = clean_text(author)
        return self._search("Auth = ?", (author,)) if author else []

    def search_by_category(self, category):
        category = clean_text(category)
        return self._search("Category = ?", (category,)) if category else []

    def search_by_publisher(self, publisher):
        publisher = clean_text(publisher)
        return self._search("Publisher = ?", (publisher,)) if publisher else []

    def search_by_book_id(self, book_id):
        book = self.get_book_by_id(book_id)
        return [book] if book is not None else []

    def add_book(self, book_name, book_id, auth, category=None, publisher=None,
                 publish_time=None, num_storage=0):
        book_name = clean_text(book_name)
        book_id = clean_text(book_id)
        auth = clean_text(auth)
        category = clean_text(category) or None
        publisher = clean_text(publisher) or None
        for ok, message in (validator.validate_book_name(book_name),
                            validator.validate_book_id(book_id),
                            validator.validate_author(auth),
                            validator.validate_category(category or ""),
                            validator.validate_publisher(publisher or "")):
            if not ok:
                return False, message
        publish_text = None
        if publish_time not in (None, ""):
            ok, message = validator.validate_date(publish_time)
            if not ok:
                return False, message
            publish_text = (publish_time.isoformat() if isinstance(publish_time, date)
                            else clean_text(publish_time))
        stock, error = _parse_stock(num_storage)
        if error:
            return False, error
        if self.get_book_by_id(book_id) is not None:
            return False, f"Book ID '{book_id}' already exists."
        result = db_manager.execute_update(
            "INSERT INTO book (BookName, BookId, Auth, Category, Publisher, PublishTime, "
            "NumStorage, NumCanBorrow, NumBookinged) VALUES (?, ?, ?, ?, ?, ?, ?, ?, 0)",
            (book_name, book_id, auth, category, publisher, publish_text, stock, stock),
        )
        if result is None:
            return False, "Failed to add the book due to a database error."
        log_operation("ADD_BOOK", _actor(), f"added book {book_id} '{book_name}' stock={stock}")
        return True, f"Book '{book_name}' (ID: {book_id}) added successfully with {stock} copies."

    def update_book(self, book_id, book_name=None, auth=None, category=None,
                    publisher=None, publish_time=None, num_storage=None):
        """Update fields that are not None. Stock changes keep the on-loan count consistent."""
        book_id = clean_text(book_id)
        if self.get_book_by_id(book_id) is None:
            return False, "Book not found."
        assignments, params = [], []
        if book_name is not None:
            name = clean_text(book_name)
            ok, message = validator.validate_book_name(name)
            if not ok:
                return False, message
            assignments.append("BookName = ?")
            params.append(name)
        if auth is not None:
            author = clean_text(auth)
            ok, message = validator.validate_author(author)
            if not ok:
                return False, message
            assignments.append("Auth = ?")
            params.append(author)
        if category is not None:
            cat = clean_text(category) or None
            ok, message = validator.validate_category(cat or "")
            if not ok:
                return False, message
            assignments.append("Category = ?")
            params.append(cat)
        if publisher is not None:
            pub = clean_text(publisher) or None
            ok, message = validator.validate_publisher(pub or "")
            if not ok:
                return False, message
            assignments.append("Publisher = ?")
            params.append(pub)
        if publish_time is not None:
            if clean_text(publish_time) == "":
                publish_text = None
            else:
                ok, message = validator.validate_date(publish_time)
                if not ok:
                    return False, message
                publish_text = (publish_time.isoformat() if isinstance(publish_time, date)
                                else clean_text(publish_time))
            assignments.append("PublishTime = ?")
            params.append(publish_text)
        new_stock = None
        if num_storage is not None:
            new_stock, error = _parse_stock(num_storage)
            if error:
                return False, error
        if not assignments and new_stock is None:
            return False, "No changes were specified."
        try:
            with db_manager.transaction() as conn:
                row = conn.execute(
                    "SELECT NumStorage, NumCanBorrow, NumBookinged FROM book WHERE BookId = ?",
                    (book_id,)).fetchone()
                if row is None:
                    raise BusinessRuleError("Book not found.")
                if new_stock is not None:
                    storage = int(row["NumStorage"] or 0)
                    on_loan = storage - int(row["NumCanBorrow"] or 0)
                    if new_stock < on_loan:
                        raise BusinessRuleError(
                            f"Stock cannot be lower than the {on_loan} copies currently on loan.")
                    if new_stock < int(row["NumBookinged"] or 0):
                        raise BusinessRuleError(
                            "Stock cannot be lower than the number of pending reservations.")
                    assignments += ["NumStorage = ?", "NumCanBorrow = ?"]
                    params += [new_stock, new_stock - on_loan]
                assignments.append("UpdateTime = CURRENT_TIMESTAMP")
                conn.execute(
                    f"UPDATE book SET {', '.join(assignments)} WHERE BookId = ?",
                    tuple(params + [book_id]))
        except (BusinessRuleError, DatabaseError) as exc:
            return False, str(exc)
        log_operation("UPDATE_BOOK", _actor(), f"updated book {book_id}")
        return True, "Book information updated successfully."

    def delete_book(self, book_id):
        """Delete a book. Only allowed when it has no circulation records."""
        book_id = clean_text(book_id)
        if self.get_book_by_id(book_id) is None:
            return False, "Book not found."
        try:
            with db_manager.transaction() as conn:
                row = conn.execute("SELECT COUNT(*) AS n FROM user_book WHERE BookId = ?",
                                   (book_id,)).fetchone()
                if int(row["n"] or 0) > 0:
                    raise BusinessRuleError(
                        "This book has circulation records and cannot be deleted.")
                conn.execute("DELETE FROM book WHERE BookId = ?", (book_id,))
        except (BusinessRuleError, DatabaseError) as exc:
            return False, str(exc)
        log_operation("DELETE_BOOK", _actor(), f"deleted book {book_id}")
        return True, f"Book {book_id} deleted successfully."

    def get_circulation_status(self, book_id):
        """Return {'book', 'borrowers', 'reservations'} or None if the book does not exist."""
        book = self.get_book_by_id(book_id)
        if book is None:
            return None
        rows = db_manager.execute_query(
            "SELECT ub.StudentId AS student_id, u.Name AS name, ub.BorrowTime AS borrow_time, "
            "ub.ReturnTime AS return_time, ub.BorrowState AS borrow_state, "
            "ub.BookingState AS booking_state FROM user_book ub "
            "LEFT JOIN user u ON u.StudentId = ub.StudentId WHERE ub.BookId = ? "
            "ORDER BY ub.BookingState, ub.BorrowTime", (book.bookId,))
        borrowers = [r for r in rows if int(r["borrow_state"] or 0) == 1]
        reservations = sorted((r for r in rows if int(r["booking_state"] or 0) > 0),
                              key=lambda r: int(r["booking_state"]))
        return {"book": book, "borrowers": borrowers, "reservations": reservations}


book_service = BookService()
