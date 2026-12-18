"""Book catalogue management: CRUD, search and inventory fields."""
from services.auth_service import auth_service
from services.errors import BusinessError, guarded
from utils.database import db_manager
from utils.logger import log_operation
from utils.validators import clean_text, parse_non_negative_int, validator

# Mapping from API field names to database column names for updates.
BOOK_FIELDS = {
    "book_name": "BookName",
    "auth": "Auth",
    "category": "Category",
    "publisher": "Publisher",
    "publish_time": "PublishTime",
    "num_storage": "NumStorage",
}


def _operator():
    return auth_service.current_student_id() or "system"


def _like_escape(keyword):
    return keyword.replace("\\", "\\\\").replace("%", "\\%").replace("_", "\\_")


class BookService:
    """CRUD and search on the book table."""

    def add_book(self, book_name, book_id, auth, category=None, publisher=None,
                 publish_time=None, num_storage=0):
        def _do():
            title = clean_text(book_name)
            bid = clean_text(book_id)
            author = clean_text(auth)
            cat = clean_text(category)
            pub = clean_text(publisher)
            when = clean_text(publish_time)
            ok, msg = validator.validate_book_title(title)
            if not ok:
                raise BusinessError(msg)
            ok, msg = validator.validate_book_id(bid)
            if not ok:
                raise BusinessError(msg)
            ok, msg = validator.validate_author(author)
            if not ok:
                raise BusinessError(msg)
            ok, msg = validator.validate_category(cat, required=False)
            if not ok:
                raise BusinessError(msg)
            ok, msg = validator.validate_publisher(pub, required=False)
            if not ok:
                raise BusinessError(msg)
            ok, msg = validator.validate_date(when, required=False)
            if not ok:
                raise BusinessError(msg)
            stock_text = "0" if num_storage is None or clean_text(num_storage) == "" else clean_text(num_storage)
            stock = parse_non_negative_int(stock_text)
            if stock is None:
                raise BusinessError("Stock quantity must be a non-negative integer.")
            if self.get_book_by_id(bid) is not None:
                raise BusinessError("Book ID already exists.")
            db_manager.execute_update(
                "INSERT INTO book (BookName, BookId, Auth, Category, Publisher, PublishTime, "
                "NumStorage, NumCanBorrow, NumBookinged) VALUES (?, ?, ?, ?, ?, ?, ?, ?, 0)",
                (title, bid, author, cat or None, pub or None, when or None, stock, stock),
            )
            log_operation("BOOK_ADD", _operator(), f"book_id={bid}, title={title}")
            return "Book added successfully."

        return guarded("BOOK_ADD", _do)

    def get_book_by_id(self, book_id):
        rows = db_manager.execute_query("SELECT * FROM book WHERE BookId = ?", (clean_text(book_id),))
        return rows[0] if rows else None

    def get_all_books(self):
        return db_manager.execute_query("SELECT * FROM book ORDER BY BookId")

    def get_book_count(self):
        rows = db_manager.execute_query("SELECT COUNT(*) AS c FROM book")
        return rows[0]["c"] if rows else 0

    # ----- search ----------------------------------------------------------
    def search_by_title(self, keyword):
        """Fuzzy match: all books whose title contains the keyword."""
        keyword = clean_text(keyword)
        if not keyword:
            return []
        return db_manager.execute_query(
            "SELECT * FROM book WHERE BookName LIKE ? ESCAPE '\\' ORDER BY BookName",
            (f"%{_like_escape(keyword)}%",),
        )

    def search_by_author(self, author):
        return db_manager.execute_query(
            "SELECT * FROM book WHERE Auth = ? ORDER BY BookName", (clean_text(author),)
        )

    def search_by_category(self, category):
        return db_manager.execute_query(
            "SELECT * FROM book WHERE Category = ? ORDER BY BookName", (clean_text(category),)
        )

    def search_by_id(self, book_id):
        """Exact match on book ID; returns a list with at most one book."""
        book = self.get_book_by_id(book_id)
        return [book] if book else []

    def search_by_publisher(self, publisher):
        return db_manager.execute_query(
            "SELECT * FROM book WHERE Publisher = ? ORDER BY BookName", (clean_text(publisher),)
        )

    # ----- update / delete -------------------------------------------------
    def update_book(self, book_id, **changes):
        """Update any of: book_name, auth, category, publisher, publish_time, num_storage."""
        bid = clean_text(book_id)

        def _do():
            unknown = set(changes) - set(BOOK_FIELDS)
            if unknown:
                raise BusinessError(f"Unknown field(s): {', '.join(sorted(unknown))}.")
            updates = {}
            with db_manager.transaction() as tx:
                book = tx.one("SELECT * FROM book WHERE BookId = ?", (bid,))
                if book is None:
                    raise BusinessError("Book not found.")
                for key, value in changes.items():
                    if value is None:
                        continue
                    column = BOOK_FIELDS[key]
                    if key == "book_name":
                        text = clean_text(value)
                        ok, msg = validator.validate_book_title(text)
                        if not ok:
                            raise BusinessError(msg)
                        updates[column] = text
                    elif key == "auth":
                        text = clean_text(value)
                        ok, msg = validator.validate_author(text)
                        if not ok:
                            raise BusinessError(msg)
                        updates[column] = text
                    elif key == "category":
                        text = clean_text(value)
                        ok, msg = validator.validate_category(text, required=False)
                        if not ok:
                            raise BusinessError(msg)
                        updates[column] = text or None
                    elif key == "publisher":
                        text = clean_text(value)
                        ok, msg = validator.validate_publisher(text, required=False)
                        if not ok:
                            raise BusinessError(msg)
                        updates[column] = text or None
                    elif key == "publish_time":
                        text = clean_text(value)
                        ok, msg = validator.validate_date(text, required=False)
                        if not ok:
                            raise BusinessError(msg)
                        updates[column] = text or None
                    elif key == "num_storage":
                        number = parse_non_negative_int(value)
                        if number is None:
                            raise BusinessError("Stock quantity must be a non-negative integer.")
                        updates[column] = number
                if not updates:
                    raise BusinessError("No changes were provided.")
                if "NumStorage" in updates:
                    new_total = updates["NumStorage"]
                    new_available = int(book["NumCanBorrow"]) + (new_total - int(book["NumStorage"]))
                    if new_available < 0:
                        raise BusinessError(
                            "Stock cannot be reduced below the number of copies currently on loan."
                        )
                    if int(book["NumBookinged"]) > new_total:
                        raise BusinessError("Stock cannot be lower than the current reservation count.")
                    updates["NumCanBorrow"] = new_available
                set_clause = ", ".join(f"{column} = ?" for column in updates)
                tx.update(f"UPDATE book SET {set_clause} WHERE BookId = ?",
                          (*updates.values(), bid))
            log_operation("BOOK_UPDATE", _operator(), f"book_id={bid}, fields={sorted(updates)}")
            return "Book information updated successfully."

        return guarded("BOOK_UPDATE", _do)

    def delete_book(self, book_id):
        """Delete a book. Only allowed when it has no circulation records."""
        bid = clean_text(book_id)

        def _do():
            with db_manager.transaction() as tx:
                book = tx.one("SELECT * FROM book WHERE BookId = ?", (bid,))
                if book is None:
                    raise BusinessError("Book not found.")
                records = tx.one("SELECT COUNT(*) AS c FROM user_book WHERE BookId = ?", (bid,))["c"]
                if records > 0:
                    raise BusinessError("This book has circulation records and cannot be deleted.")
                tx.update("DELETE FROM book WHERE BookId = ?", (bid,))
            log_operation("BOOK_DELETE", _operator(), f"book_id={bid}")
            return "Book deleted successfully."

        return guarded("BOOK_DELETE", _do)

    # ----- status ----------------------------------------------------------
    def get_book_status(self, book_id):
        """Return book details with active loans and reservation queue, or None."""
        bid = clean_text(book_id)
        book = self.get_book_by_id(bid)
        if book is None:
            return None
        loans = db_manager.execute_query(
            "SELECT ub.StudentId, u.Name, ub.BorrowTime FROM user_book ub "
            "JOIN user u ON u.StudentId = ub.StudentId "
            "WHERE ub.BookId = ? AND ub.BorrowState = 1 ORDER BY ub.BorrowTime",
            (bid,),
        )
        reservations = db_manager.execute_query(
            "SELECT ub.StudentId, u.Name, ub.BookingState FROM user_book ub "
            "JOIN user u ON u.StudentId = ub.StudentId "
            "WHERE ub.BookId = ? AND ub.BookingState > 0 ORDER BY ub.BookingState",
            (bid,),
        )
        returned = db_manager.execute_query(
            "SELECT COUNT(*) AS c FROM user_book WHERE BookId = ? "
            "AND BorrowState = 0 AND ReturnTime IS NOT NULL",
            (bid,),
        )
        return {
            "book": book,
            "active_loans": loans,
            "reservations": reservations,
            "returned_count": returned[0]["c"] if returned else 0,
        }


book_service = BookService()
