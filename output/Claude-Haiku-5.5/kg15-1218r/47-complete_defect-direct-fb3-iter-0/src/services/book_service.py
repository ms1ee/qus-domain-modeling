"""Book catalogue service: CRUD operations, multi-condition search and inventory checks."""
from config.settings import LOW_STOCK_THRESHOLD
from services.common import actor_id, normalize_date, opt_text
from utils.database import db_manager, friendly_db_error
from utils.logger import log_operation
from utils.validators import validator

BOOK_COLUMNS = (
    "BookName, BookId, Auth, Category, Publisher, PublishTime, "
    "NumStorage, NumCanBorrow, NumBookinged, CreateTime, UpdateTime"
)


class BookService:
    """Business operations on books and inventory."""

    @staticmethod
    def _list(where="", params=()):
        sql = f"SELECT {BOOK_COLUMNS} FROM book"
        if where:
            sql += f" WHERE {where}"
        sql += " ORDER BY BookName, BookId"
        return db_manager.execute_query(sql, params)

    def add_book(self, book_name, book_id, auth, category=None, publisher=None, publish_time=None, num_storage=0):
        """Add a book with all 7 information items. Returns (bool, str)."""
        if num_storage is None:
            num_storage = 0
        publish_time = normalize_date(publish_time)
        checks = [
            validator.validate_book_title(book_name),
            validator.validate_book_id(book_id),
            validator.validate_author(auth),
            validator.validate_category(category),
            validator.validate_publisher(publisher),
            validator.validate_optional_date(publish_time),
            validator.validate_stock(num_storage),
        ]
        for ok, message in checks:
            if not ok:
                return False, message
        bid = str(book_id).strip()
        name = str(book_name).strip()
        stock = int(str(num_storage).strip())
        try:
            with db_manager.transaction():
                if db_manager.execute_query("SELECT BookId FROM book WHERE BookId = ?", (bid,)):
                    return False, f"Book ID {bid} already exists."
                db_manager.execute_update(
                    "INSERT INTO book (BookName, BookId, Auth, Category, Publisher, PublishTime, "
                    "NumStorage, NumCanBorrow, NumBookinged) VALUES (?, ?, ?, ?, ?, ?, ?, ?, 0)",
                    (name, bid, str(auth).strip(), opt_text(category), opt_text(publisher),
                     opt_text(publish_time), stock, stock),
                )
        except Exception as exc:
            return False, friendly_db_error("add_book", exc)
        log_operation("ADD_BOOK", actor_id(), f"{bid} '{name}' stock={stock}")
        return True, f"Book '{name}' ({bid}) added successfully with {stock} copies."

    def get_book_by_id(self, book_id):
        """Return the book record or None (exact match on book ID)."""
        bid = str(book_id or "").strip()
        if not bid:
            return None
        rows = db_manager.execute_query(f"SELECT {BOOK_COLUMNS} FROM book WHERE BookId = ?", (bid,))
        return rows[0] if rows else None

    def get_all_books(self):
        return self._list()

    def count_books(self):
        return db_manager.execute_query("SELECT COUNT(*) AS c FROM book")[0]["c"]

    def search_by_title(self, keyword):
        """Fuzzy title search: all books whose title contains the keyword."""
        kw = str(keyword or "").strip()
        if not kw:
            return []
        escaped = kw.replace("\\", "\\\\").replace("%", "\\%").replace("_", "\\_")
        return self._list("BookName LIKE ? ESCAPE '\\'", (f"%{escaped}%",))

    def search_by_author(self, author):
        """Exact author search."""
        text = str(author or "").strip()
        return self._list("Auth = ?", (text,)) if text else []

    def search_by_category(self, category):
        """Filter by category."""
        text = str(category or "").strip()
        return self._list("Category = ?", (text,)) if text else []

    def search_by_publisher(self, publisher):
        """Search by publisher."""
        text = str(publisher or "").strip()
        return self._list("Publisher = ?", (text,)) if text else []

    def search_by_book_id(self, book_id):
        """Exact book ID search returning at most one book."""
        book = self.get_book_by_id(book_id)
        return [book] if book else []

    def get_low_stock_books(self, threshold=LOW_STOCK_THRESHOLD):
        """Books whose stock quantity is below the threshold."""
        return db_manager.execute_query(
            "SELECT BookName, BookId, NumStorage FROM book WHERE NumStorage < ? ORDER BY NumStorage, BookName",
            (threshold,),
        )

    def update_book(self, book_id, book_name=None, auth=None, category=None, publisher=None,
                    publish_time=None, num_storage=None):
        """Update book information. None means unchanged; empty optional text clears it."""
        bid = str(book_id or "").strip()
        ok, message = validator.validate_book_id(bid)
        if not ok:
            return False, message
        publish_time = normalize_date(publish_time)
        checks = []
        if book_name is not None:
            checks.append(validator.validate_book_title(book_name))
        if auth is not None:
            checks.append(validator.validate_author(auth))
        if category is not None:
            checks.append(validator.validate_category(category))
        if publisher is not None:
            checks.append(validator.validate_publisher(publisher))
        if publish_time is not None:
            checks.append(validator.validate_optional_date(publish_time))
        if num_storage is not None:
            checks.append(validator.validate_stock(num_storage))
        for ok, message in checks:
            if not ok:
                return False, message
        fields = {}
        if book_name is not None:
            fields["BookName"] = str(book_name).strip()
        if auth is not None:
            fields["Auth"] = str(auth).strip()
        if category is not None:
            fields["Category"] = opt_text(category)
        if publisher is not None:
            fields["Publisher"] = opt_text(publisher)
        if publish_time is not None:
            fields["PublishTime"] = opt_text(publish_time)
        try:
            with db_manager.transaction():
                book = self.get_book_by_id(bid)
                if book is None:
                    return False, "Book not found."
                if num_storage is not None:
                    new_total = int(str(num_storage).strip())
                    on_loan = book["NumStorage"] - book["NumCanBorrow"]
                    new_available = new_total - on_loan
                    if new_available < 0:
                        return False, f"Cannot set stock to {new_total}: {on_loan} copy(ies) are currently on loan."
                    if book["NumBookinged"] > new_total:
                        return False, f"Cannot set stock to {new_total}: {book['NumBookinged']} reservation(s) are pending."
                    fields["NumStorage"] = new_total
                    fields["NumCanBorrow"] = new_available
                if not fields:
                    return False, "No changes were specified."
                assignments = ", ".join(f"{column} = ?" for column in fields)
                db_manager.execute_update(
                    f"UPDATE book SET {assignments}, UpdateTime = CURRENT_TIMESTAMP WHERE BookId = ?",
                    list(fields.values()) + [bid],
                )
        except Exception as exc:
            return False, friendly_db_error("update_book", exc)
        log_operation("UPDATE_BOOK", actor_id(), f"book {bid} updated fields={','.join(fields)}")
        return True, f"Book {bid} updated successfully."

    def delete_book(self, book_id):
        """Delete a book that has no active loans or reservations. Returns (bool, str)."""
        bid = str(book_id or "").strip()
        title = None
        try:
            with db_manager.transaction():
                book = self.get_book_by_id(bid)
                if book is None:
                    return False, "Book not found."
                title = book["BookName"]
                active = db_manager.execute_query(
                    "SELECT COUNT(*) AS c FROM user_book WHERE BookId = ? AND (BorrowState = 1 OR BookingState > 0)",
                    (bid,),
                )[0]["c"]
                if active:
                    return False, "Cannot delete: the book has active loans or reservations."
                db_manager.execute_update("DELETE FROM user_book WHERE BookId = ?", (bid,))
                db_manager.execute_update("DELETE FROM book WHERE BookId = ?", (bid,))
        except Exception as exc:
            return False, friendly_db_error("delete_book", exc)
        log_operation("DELETE_BOOK", actor_id(), f"book {bid} '{title}' deleted")
        return True, f"Book '{title}' ({bid}) has been deleted."


book_service = BookService()
