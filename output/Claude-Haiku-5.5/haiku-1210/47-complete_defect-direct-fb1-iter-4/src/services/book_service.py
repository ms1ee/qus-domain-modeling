"""Book catalogue service: CRUD, multi-condition search and inventory queries."""

from config.settings import LOW_STOCK_THRESHOLD
from services.auth_service import current_actor
from utils.database import DatabaseError, db_manager
from utils.logger import log_operation
from utils.validators import validator

BOOK_SELECT = (
    "SELECT BookName, BookId, Auth, Category, Publisher, PublishTime, NumStorage, "
    "NumCanBorrow, NumBookinged, CreateTime, UpdateTime FROM book"
)


def _clean(value):
    return "" if value is None else str(value).strip()


def _optional(value):
    text = _clean(value)
    return text if text else None


class BookService:
    """Operations on the ``book`` table."""

    # ------------------------------------------------------------ CRUD
    def add_book(self, book_name, book_id, auth, category=None, publisher=None,
                 publish_time=None, num_storage=0):
        name = _clean(book_name)
        bid = _clean(book_id)
        author = _clean(auth)
        category = _optional(category)
        publisher = _optional(publisher)
        publish_time = _optional(publish_time)
        stock_text = _clean(num_storage) if num_storage is not None else "0"
        if stock_text == "":
            stock_text = "0"

        checks = (
            validator.validate_book_title(name),
            validator.validate_book_id(bid),
            validator.validate_author(author),
            validator.validate_category(category),
            validator.validate_publisher(publisher),
            validator.validate_publish_time(publish_time),
            validator.validate_stock(stock_text),
        )
        for ok, msg in checks:
            if not ok:
                return False, msg

        stock = int(stock_text)
        if self.get_book_by_id(bid) is not None:
            return False, f"A book with ID '{bid}' already exists."

        try:
            db_manager.execute_update(
                "INSERT INTO book (BookName, BookId, Auth, Category, Publisher, PublishTime, "
                "NumStorage, NumCanBorrow, NumBookinged) VALUES (?, ?, ?, ?, ?, ?, ?, ?, 0)",
                (name, bid, author, category, publisher, publish_time, stock, stock),
            )
        except DatabaseError:
            return False, "Could not add the book due to a database error."

        log_operation("BOOK_ADD", current_actor(), f"book {bid} '{name}' added, stock {stock}")
        return True, f"Book '{name}' added successfully (Book ID: {bid}, stock: {stock})."

    def get_book_by_id(self, book_id):
        bid = _clean(book_id)
        if not bid:
            return None
        try:
            rows = db_manager.execute_query(BOOK_SELECT + " WHERE BookId = ?", (bid,))
        except DatabaseError:
            return None
        return rows[0] if rows else None

    def get_all_books(self):
        try:
            return db_manager.execute_query(BOOK_SELECT + " ORDER BY BookName, BookId")
        except DatabaseError:
            return []

    def count_books(self):
        try:
            return int(db_manager.scalar("SELECT COUNT(*) FROM book") or 0)
        except DatabaseError:
            return 0

    def get_total_stock(self):
        try:
            return int(db_manager.scalar("SELECT COALESCE(SUM(NumStorage), 0) FROM book") or 0)
        except DatabaseError:
            return 0

    def update_book(self, book_id, book_name=None, auth=None, category=None, publisher=None,
                    publish_time=None, num_storage=None):
        """Update book fields. None means 'leave unchanged'."""
        bid = _clean(book_id)
        current = self.get_book_by_id(bid)
        if current is None:
            return False, "Book not found."

        assignments = []
        params = []
        if book_name is not None:
            ok, msg = validator.validate_book_title(book_name)
            if not ok:
                return False, msg
            assignments.append("BookName = ?")
            params.append(_clean(book_name))
        if auth is not None:
            ok, msg = validator.validate_author(auth)
            if not ok:
                return False, msg
            assignments.append("Auth = ?")
            params.append(_clean(auth))
        if category is not None:
            ok, msg = validator.validate_category(category)
            if not ok:
                return False, msg
            assignments.append("Category = ?")
            params.append(_optional(category))
        if publisher is not None:
            ok, msg = validator.validate_publisher(publisher)
            if not ok:
                return False, msg
            assignments.append("Publisher = ?")
            params.append(_optional(publisher))
        if publish_time is not None:
            ok, msg = validator.validate_publish_time(publish_time)
            if not ok:
                return False, msg
            assignments.append("PublishTime = ?")
            params.append(_optional(publish_time))
        if num_storage is not None:
            ok, msg = validator.validate_stock(num_storage)
            if not ok:
                return False, msg
            new_stock = int(_clean(num_storage))
            old_stock = int(current["NumStorage"] or 0)
            old_available = int(current["NumCanBorrow"] or 0)
            new_available = max(0, min(new_stock, old_available + (new_stock - old_stock)))
            assignments.append("NumStorage = ?")
            params.append(new_stock)
            assignments.append("NumCanBorrow = ?")
            params.append(new_available)

        if not assignments:
            return False, "No changes were provided."

        assignments.append("UpdateTime = CURRENT_TIMESTAMP")
        params.append(bid)
        try:
            db_manager.execute_update(
                f"UPDATE book SET {', '.join(assignments)} WHERE BookId = ?", params
            )
        except DatabaseError:
            return False, "Update failed due to a database error."

        log_operation("BOOK_UPDATE", current_actor(), f"book {bid} updated")
        title = _clean(book_name) or current["BookName"]
        return True, f"Book '{title}' (ID: {bid}) updated successfully."

    def delete_book(self, book_id):
        """Delete a book. Refused while copies are on loan or reservations exist."""
        bid = _clean(book_id)
        if self.get_book_by_id(bid) is None:
            return False, "Book not found."
        try:
            with db_manager.transaction() as tx:
                busy = int(tx.scalar(
                    "SELECT COUNT(*) FROM user_book WHERE BookId = ? "
                    "AND (BorrowState = 1 OR BookingState > 0)",
                    (bid,),
                ) or 0)
                if busy:
                    return False, ("This book cannot be deleted while copies are on loan "
                                   "or reservations exist.")
                tx.update("DELETE FROM user_book WHERE BookId = ?", (bid,))
                tx.update("DELETE FROM book WHERE BookId = ?", (bid,))
        except DatabaseError:
            return False, "Deletion failed due to a database error."
        log_operation("BOOK_DELETE", current_actor(), f"book {bid} deleted")
        return True, f"Book {bid} has been deleted."

    # ---------------------------------------------------------- search
    def _search(self, condition, params=()):
        try:
            return db_manager.execute_query(
                BOOK_SELECT + " WHERE " + condition + " ORDER BY BookName, BookId", params
            )
        except DatabaseError:
            return []

    def search_by_title(self, keyword):
        """Fuzzy match: every book whose title contains the keyword."""
        text = _clean(keyword)
        if not text:
            return []
        escaped = text.replace("\\", "\\\\").replace("%", "\\%").replace("_", "\\_")
        return self._search("BookName LIKE ? ESCAPE '\\'", (f"%{escaped}%",))

    def search_by_author(self, author):
        """Exact match on the author name."""
        return self._search("Auth = ?", (_clean(author),))

    def search_by_category(self, category):
        """Filter: all books in the given category."""
        return self._search("Category = ?", (_clean(category),))

    def search_by_id(self, book_id):
        """Exact match on book ID (returns at most one record)."""
        return self._search("BookId = ?", (_clean(book_id),))

    def search_by_publisher(self, publisher):
        """All books from the given publisher."""
        return self._search("Publisher = ?", (_clean(publisher),))

    def get_low_stock_books(self, threshold=LOW_STOCK_THRESHOLD):
        try:
            return db_manager.execute_query(
                "SELECT BookName, BookId, NumStorage FROM book WHERE NumStorage < ? "
                "ORDER BY NumStorage, BookName",
                (int(threshold),),
            )
        except DatabaseError:
            return []

    def get_book_status(self, book_id):
        """Detailed book information with its current circulation status."""
        book = self.get_book_by_id(book_id)
        if book is None:
            return None
        bid = book["BookId"]
        try:
            loans = db_manager.execute_query(
                "SELECT StudentId, BorrowTime FROM user_book WHERE BookId = ? AND BorrowState = 1 "
                "ORDER BY BorrowTime, RecordId", (bid,))
            reservations = db_manager.execute_query(
                "SELECT StudentId, BookingState AS QueueNo FROM user_book "
                "WHERE BookId = ? AND BookingState > 0 ORDER BY BookingState", (bid,))
            history = int(db_manager.scalar(
                "SELECT COUNT(*) FROM user_book WHERE BookId = ? AND BorrowState = 0 "
                "AND BookingState = 0 AND ReturnTime IS NOT NULL", (bid,)) or 0)
        except DatabaseError:
            loans, reservations, history = [], [], 0
        return {
            "book": book,
            "active_loans": loans,
            "reservations": reservations,
            "history_count": history,
        }


book_service = BookService()
