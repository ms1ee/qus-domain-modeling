"""Book catalogue service: CRUD operations, search and inventory fields."""
from services.auth_service import auth_service
from utils.database import db_manager, DatabaseError
from utils.logger import log_operation
from utils.validators import validator


def _clean(value):
    return "" if value is None else str(value).strip()


def _escape_like(text):
    return text.replace("!", "!!").replace("%", "!%").replace("_", "!_")


class BookService:
    """Maintains book records and the available / reserved inventory counters.

    NumStorage is the total number of copies, NumCanBorrow the copies currently on the shelf
    (available), and NumBookinged the number of users waiting in the reservation queue.
    """

    def get_book_by_id(self, book_id):
        bid = _clean(book_id)
        if not bid:
            return None
        try:
            rows = db_manager.execute_query("SELECT * FROM book WHERE BookId = ?", (bid,))
        except DatabaseError:
            return None
        return rows[0] if rows else None

    def get_all_books(self):
        try:
            return db_manager.execute_query("SELECT * FROM book ORDER BY BookId")
        except DatabaseError:
            return []

    def count_books(self):
        try:
            rows = db_manager.execute_query("SELECT COUNT(*) AS cnt FROM book")
            return rows[0]["cnt"] if rows else 0
        except DatabaseError:
            return 0

    def search_books(self, criterion, keyword):
        """Search by 'title' (fuzzy), 'author', 'category', 'book_id' or 'publisher' (exact)."""
        key = _clean(keyword)
        if not key:
            return []
        mode = _clean(criterion).lower()
        try:
            if mode == "title":
                return db_manager.execute_query(
                    "SELECT * FROM book WHERE BookName LIKE ? ESCAPE '!' ORDER BY BookName",
                    (f"%{_escape_like(key)}%",),
                )
            columns = {"author": "Auth", "category": "Category", "book_id": "BookId", "publisher": "Publisher"}
            column = columns.get(mode)
            if column is None:
                return []
            return db_manager.execute_query(
                f"SELECT * FROM book WHERE {column} = ? ORDER BY BookId", (key,)
            )
        except DatabaseError:
            return []

    def add_book(self, book_name, book_id, auth, category=None, publisher=None,
                 publish_time=None, num_storage=0):
        name = _clean(book_name)
        bid = _clean(book_id)
        author = _clean(auth)
        cat = _clean(category)
        pub = _clean(publisher)
        pub_date = _clean(publish_time)
        stock_text = "0" if num_storage is None or _clean(num_storage) == "" else _clean(num_storage)

        checks = [
            validator.validate_book_title(name),
            validator.validate_book_id(bid),
            validator.validate_author(author),
            validator.validate_category(cat),
            validator.validate_publisher(pub),
            validator.validate_optional_date(pub_date),
            validator.validate_stock(stock_text),
        ]
        for ok, err in checks:
            if not ok:
                return False, err

        if self.get_book_by_id(bid) is not None:
            return False, f"Book ID {bid} already exists. Use the update function to change its information."

        stock = int(stock_text)
        try:
            db_manager.execute_update(
                "INSERT INTO book (BookName, BookId, Auth, Category, Publisher, PublishTime, "
                "NumStorage, NumCanBorrow, NumBookinged) VALUES (?, ?, ?, ?, ?, ?, ?, ?, 0)",
                (name, bid, author, cat or None, pub or None, pub_date or None, stock, stock),
            )
        except DatabaseError:
            return False, "Failed to add the book because of a database error."
        log_operation("add_book", auth_service.current_student_id() or "system",
                      f"book_id={bid} title={name} stock={stock}")
        return True, f"Book '{name}' (ID {bid}) was added with {stock} copy(ies)."

    def update_book(self, book_id, book_name=None, auth=None, category=None,
                    publisher=None, publish_time=None, num_storage=None):
        bid = _clean(book_id)
        updates, params = [], []

        if book_name is not None:
            ok, err = validator.validate_book_title(book_name)
            if not ok:
                return False, err
            updates.append("BookName = ?")
            params.append(_clean(book_name))
        if auth is not None:
            ok, err = validator.validate_author(auth)
            if not ok:
                return False, err
            updates.append("Auth = ?")
            params.append(_clean(auth))
        if category is not None:
            ok, err = validator.validate_category(category)
            if not ok:
                return False, err
            updates.append("Category = ?")
            params.append(_clean(category) or None)
        if publisher is not None:
            ok, err = validator.validate_publisher(publisher)
            if not ok:
                return False, err
            updates.append("Publisher = ?")
            params.append(_clean(publisher) or None)
        if publish_time is not None:
            ok, err = validator.validate_optional_date(publish_time)
            if not ok:
                return False, err
            updates.append("PublishTime = ?")
            params.append(_clean(publish_time) or None)

        stock_value = None
        if num_storage is not None:
            text = _clean(num_storage)
            ok, err = validator.validate_stock(text)
            if not ok:
                return False, err
            stock_value = int(text)

        if not updates and stock_value is None:
            return False, "No changes were specified."

        try:
            with db_manager.transaction() as conn:
                book = conn.execute("SELECT * FROM book WHERE BookId = ?", (bid,)).fetchone()
                if book is None:
                    return False, "Book not found."
                if stock_value is not None:
                    on_loan = book["NumStorage"] - book["NumCanBorrow"]
                    if stock_value < on_loan:
                        return False, f"Stock cannot be lower than the {on_loan} copy(ies) currently on loan."
                    if stock_value < book["NumBookinged"]:
                        return False, (f"Stock cannot be lower than the {book['NumBookinged']} "
                                       f"active reservation(s).")
                    updates.append("NumStorage = ?")
                    params.append(stock_value)
                    updates.append("NumCanBorrow = ?")
                    params.append(stock_value - on_loan)
                updates.append("UpdateTime = CURRENT_TIMESTAMP")
                conn.execute(f"UPDATE book SET {', '.join(updates)} WHERE BookId = ?",
                             tuple(params + [bid]))
        except DatabaseError:
            return False, "Update failed because of a database error."
        log_operation("update_book", auth_service.current_student_id() or "system", f"book_id={bid}")
        return True, f"Book {bid} was updated successfully."

    def delete_book(self, book_id):
        """Delete a book only when no copy is on loan and no reservation is queued."""
        bid = _clean(book_id)
        try:
            with db_manager.transaction() as conn:
                book = conn.execute("SELECT * FROM book WHERE BookId = ?", (bid,)).fetchone()
                if book is None:
                    return False, "Book not found."
                on_loan = conn.execute(
                    "SELECT COUNT(*) AS cnt FROM user_book WHERE BookId = ? AND BorrowState = 1", (bid,)
                ).fetchone()["cnt"]
                if on_loan:
                    return False, f"Cannot delete: {on_loan} copy(ies) are still on loan."
                queued = conn.execute(
                    "SELECT COUNT(*) AS cnt FROM user_book WHERE BookId = ? AND BookingState > 0", (bid,)
                ).fetchone()["cnt"]
                if queued:
                    return False, "Cannot delete: the book has active reservations."
                title = book["BookName"]
                conn.execute("DELETE FROM circulation_history WHERE BookId = ?", (bid,))
                conn.execute("DELETE FROM user_book WHERE BookId = ?", (bid,))
                conn.execute("DELETE FROM book WHERE BookId = ?", (bid,))
        except DatabaseError:
            return False, "Deletion failed because of a database error."
        log_operation("delete_book", auth_service.current_student_id() or "system", f"book_id={bid}")
        return True, f"Book '{title}' (ID {bid}) was deleted."


book_service = BookService()
