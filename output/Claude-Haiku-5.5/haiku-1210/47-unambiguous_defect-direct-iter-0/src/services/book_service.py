"""Book catalogue management: CRUD, multi-condition search, status and inventory."""
from utils.database import db_manager, DatabaseError
from utils.dates import due_date_str, is_overdue
from utils.logger import log_operation
from utils.validators import validator


def _operator_id():
    from services.auth_service import auth_service  # lazy import avoids a circular dependency
    user = auth_service.current_user
    return user["StudentId"] if user else "SYSTEM"


def _clean(value):
    return "" if value is None else str(value).strip()


def _escape_like(text):
    return text.replace("\\", "\\\\").replace("%", "\\%").replace("_", "\\_")


class BookService:
    """Book CRUD and inventory operations.

    Inventory model: NumStorage is the total stock, NumCanBorrow is the number of
    copies currently available for loan (decremented on borrow, incremented on
    return), and NumBookinged is the reservation queue length.
    """

    def get_book_by_id(self, book_id):
        bid = _clean(book_id)
        if not bid:
            return None
        rows = db_manager.execute_query("SELECT * FROM book WHERE BookId = ?", (bid,))
        return rows[0] if rows else None

    def get_all_books(self):
        return db_manager.execute_query("SELECT * FROM book ORDER BY BookId")

    def add_book(self, book_name, book_id, auth, category=None, publisher=None,
                 publish_time=None, num_storage=0):
        """Add a book with all 7 data items. Duplicate book IDs are rejected."""
        bid = _clean(book_id)
        ok, message = validator.validate_book_id(bid)
        if not ok:
            return False, message
        ok, message = validator.validate_book_title(book_name)
        if not ok:
            return False, message
        ok, message = validator.validate_author(auth)
        if not ok:
            return False, message
        ok, message = validator.validate_category(category)
        if not ok:
            return False, message
        ok, message = validator.validate_publisher(publisher)
        if not ok:
            return False, message
        ok, message = validator.validate_optional_date(publish_time)
        if not ok:
            return False, message
        stock_text = _clean(num_storage) or "0"
        ok, message = validator.validate_non_negative_int(stock_text)
        if not ok:
            return False, message

        name = _clean(book_name)
        author = _clean(auth)
        cat = _clean(category) or None
        pub = _clean(publisher) or None
        ptime = _clean(publish_time) or None
        stock = int(stock_text)
        try:
            with db_manager.transaction() as tx:
                if tx.query("SELECT 1 AS found FROM book WHERE BookId = ?", (bid,)):
                    return False, f"Book ID '{bid}' already exists. Use 'Modify book' to change its details or stock."
                tx.update(
                    "INSERT INTO book (BookName, BookId, Auth, Category, Publisher, PublishTime, "
                    "NumStorage, NumCanBorrow, NumBookinged) VALUES (?, ?, ?, ?, ?, ?, ?, ?, 0)",
                    (name, bid, author, cat, pub, ptime, stock, stock),
                )
        except DatabaseError:
            return False, "Could not add the book because of a database error. Please try again."
        log_operation("ADD_BOOK", _operator_id(), f"book_id={bid}, title={name}, stock={stock}")
        return True, f"Book '{name}' (ID: {bid}) added successfully with {stock} copies."

    def update_book(self, book_id, book_name=None, auth=None, category=None, publisher=None,
                    publish_time=None, num_storage=None):
        """Modify book details and/or stock. None leaves a field unchanged; '' clears optional fields."""
        bid = _clean(book_id)
        if self.get_book_by_id(bid) is None:
            return False, "Book not found."
        assignments, params = [], []
        if book_name is not None:
            ok, message = validator.validate_book_title(book_name)
            if not ok:
                return False, message
            assignments.append("BookName = ?")
            params.append(_clean(book_name))
        if auth is not None:
            ok, message = validator.validate_author(auth)
            if not ok:
                return False, message
            assignments.append("Auth = ?")
            params.append(_clean(auth))
        if category is not None:
            ok, message = validator.validate_category(category)
            if not ok:
                return False, message
            assignments.append("Category = ?")
            params.append(_clean(category) or None)
        if publisher is not None:
            ok, message = validator.validate_publisher(publisher)
            if not ok:
                return False, message
            assignments.append("Publisher = ?")
            params.append(_clean(publisher) or None)
        if publish_time is not None:
            ok, message = validator.validate_optional_date(publish_time)
            if not ok:
                return False, message
            assignments.append("PublishTime = ?")
            params.append(_clean(publish_time) or None)
        new_stock = None
        if num_storage is not None:
            ok, message = validator.validate_non_negative_int(num_storage)
            if not ok:
                return False, message
            new_stock = int(_clean(num_storage))
        if not assignments and new_stock is None:
            return False, "No changes were provided."

        blocked = None
        try:
            with db_manager.transaction() as tx:
                rows = tx.query("SELECT * FROM book WHERE BookId = ?", (bid,))
                if not rows:
                    blocked = "Book not found."
                else:
                    current = rows[0]
                    if new_stock is not None:
                        on_loan = int(current["NumStorage"]) - int(current["NumCanBorrow"])
                        reserved = int(current["NumBookinged"])
                        new_available = new_stock - on_loan
                        if new_stock < reserved:
                            blocked = f"Stock cannot be lower than the {reserved} active reservation(s)."
                        elif new_available < 0:
                            blocked = f"Stock cannot be lower than the {on_loan} copies currently on loan."
                        else:
                            assignments.extend(["NumStorage = ?", "NumCanBorrow = ?"])
                            params.extend([new_stock, new_available])
                    if blocked is None:
                        assignments.append("UpdateTime = CURRENT_TIMESTAMP")
                        tx.update(
                            f"UPDATE book SET {', '.join(assignments)} WHERE BookId = ?",
                            tuple(params + [bid]),
                        )
        except DatabaseError:
            return False, "Update failed because of a database error."
        if blocked:
            return False, blocked
        log_operation("UPDATE_BOOK", _operator_id(), f"book_id={bid}")
        return True, "Book information updated successfully. The modification has been saved."

    def delete_book(self, book_id):
        """Delete a book with no active loans or reservations (history rows are removed with it)."""
        bid = _clean(book_id)
        if self.get_book_by_id(bid) is None:
            return False, "Book not found."
        blocked = None
        try:
            with db_manager.transaction() as tx:
                active = tx.query(
                    "SELECT COUNT(*) AS c FROM user_book WHERE BookId = ? "
                    "AND (BorrowState = 1 OR BookingState > 0)",
                    (bid,),
                )[0]["c"]
                if active > 0:
                    blocked = "Book cannot be deleted while it has active loans or reservations."
                else:
                    tx.update("DELETE FROM user_book WHERE BookId = ?", (bid,))
                    tx.update("DELETE FROM book WHERE BookId = ?", (bid,))
        except DatabaseError:
            return False, "Deletion failed because of a database error."
        if blocked:
            return False, blocked
        log_operation("DELETE_BOOK", _operator_id(), f"book_id={bid}")
        return True, f"Book {bid} has been deleted."

    def search_books(self, title=None, author=None, category=None, book_id=None, publisher=None):
        """Multi-condition search (conditions are combined with AND).

        title: fuzzy (partial, case-insensitive); others: exact match.
        """
        conditions, params = [], []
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
        sql += " ORDER BY BookId"
        return db_manager.execute_query(sql, tuple(params))

    def get_book_status(self, book_id):
        """Return book details with current borrowers and reservation queue, or None."""
        book = self.get_book_by_id(book_id)
        if book is None:
            return None
        bid = book["BookId"]
        borrowers = db_manager.execute_query(
            "SELECT ub.StudentId, u.Name, ub.BorrowTime FROM user_book ub "
            "JOIN user u ON u.StudentId = ub.StudentId "
            "WHERE ub.BookId = ? AND ub.BorrowState = 1 ORDER BY ub.BorrowTime",
            (bid,),
        )
        for item in borrowers:
            item["DueDate"] = due_date_str(item["BorrowTime"])
            item["Status"] = "OVERDUE" if is_overdue(item["BorrowTime"]) else "On loan"
        queue = db_manager.execute_query(
            "SELECT ub.BookingState AS QueueNo, ub.StudentId, u.Name FROM user_book ub "
            "JOIN user u ON u.StudentId = ub.StudentId "
            "WHERE ub.BookId = ? AND ub.BookingState > 0 ORDER BY ub.BookingState",
            (bid,),
        )
        return {"book": book, "borrowers": borrowers, "queue": queue}


book_service = BookService()
