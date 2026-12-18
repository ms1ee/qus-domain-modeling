"""Book catalogue management: CRUD, search and stock checks."""
from config.settings import LOW_STOCK_THRESHOLD
from models.book import Book
from services.auth_service import auth_service
from utils.database import DatabaseOperationError, db_manager
from utils.logger import log_operation
from utils.validators import clean_text, validator


class BookService:
    def _operator(self) -> str:
        return auth_service.current_operator()

    def _query_books(self, sql, params=()) -> list:
        try:
            rows = db_manager.execute_query(sql, params)
        except DatabaseOperationError:
            return []
        return [Book.from_row(r) for r in rows]

    def add_book(self, book_name, book_id, auth, category=None, publisher=None, publish_time=None, num_storage=0):
        name = clean_text(book_name)
        bid = clean_text(book_id)
        author = clean_text(auth)
        cat = clean_text(category)
        pub = clean_text(publisher)
        pt = clean_text(publish_time)
        ok, err = validator.validate_book_name(name)
        if not ok:
            return False, err
        ok, err = validator.validate_book_id(bid)
        if not ok:
            return False, err
        ok, err = validator.validate_author(author)
        if not ok:
            return False, err
        if cat is not None:
            ok, err = validator.validate_category(cat)
            if not ok:
                return False, err
        if pub is not None:
            ok, err = validator.validate_publisher(pub)
            if not ok:
                return False, err
        if pt is not None:
            ok, err = validator.validate_date(pt)
            if not ok:
                return False, err
        stock_text = "0" if num_storage is None else str(num_storage)
        ok, err = validator.validate_stock(stock_text)
        if not ok:
            return False, err
        stock = int(stock_text.strip())
        if self.get_book_by_id(bid) is not None:
            return False, f"Book ID '{bid}' already exists. Use update to change its information."
        try:
            db_manager.execute_update(
                "INSERT INTO book (BookName, BookId, Auth, Category, Publisher, PublishTime, "
                "NumStorage, NumCanBorrow, NumBookinged) VALUES (?, ?, ?, ?, ?, ?, ?, ?, 0)",
                (name, bid, author, cat, pub, pt, stock, stock),
            )
        except DatabaseOperationError:
            return False, "Adding the book failed because of a database error."
        log_operation("BOOK_ADD", self._operator(), f"Added book {bid}: {name}")
        return True, f"Book '{name}' (ID: {bid}) added successfully with {stock} copies."

    def get_book_by_id(self, book_id):
        bid = clean_text(book_id)
        if bid is None:
            return None
        try:
            rows = db_manager.execute_query("SELECT * FROM book WHERE BookId = ?", (bid,))
        except DatabaseOperationError:
            return None
        return Book.from_row(rows[0]) if rows else None

    def update_book(self, book_id, book_name=None, auth=None, category=None, publisher=None,
                    publish_time=None, num_storage=None):
        bid = clean_text(book_id)
        if bid is None:
            return False, "Book ID cannot be empty."
        if self.get_book_by_id(bid) is None:
            return False, f"No book found with ID '{bid}'."
        assignments, params, changed = [], [], []
        if book_name is not None:
            value = clean_text(book_name)
            ok, err = validator.validate_book_name(value)
            if not ok:
                return False, err
            assignments.append("BookName = ?")
            params.append(value)
            changed.append("title")
        if auth is not None:
            value = clean_text(auth)
            ok, err = validator.validate_author(value)
            if not ok:
                return False, err
            assignments.append("Auth = ?")
            params.append(value)
            changed.append("author")
        if category is not None:
            value = clean_text(category)
            if value is not None:
                ok, err = validator.validate_category(value)
                if not ok:
                    return False, err
            assignments.append("Category = ?")
            params.append(value)
            changed.append("category")
        if publisher is not None:
            value = clean_text(publisher)
            if value is not None:
                ok, err = validator.validate_publisher(value)
                if not ok:
                    return False, err
            assignments.append("Publisher = ?")
            params.append(value)
            changed.append("publisher")
        if publish_time is not None:
            value = clean_text(publish_time)
            if value is not None:
                ok, err = validator.validate_date(value)
                if not ok:
                    return False, err
            assignments.append("PublishTime = ?")
            params.append(value)
            changed.append("publish time")
        try:
            with db_manager.lock:
                if num_storage is not None:
                    stock_text = str(num_storage)
                    ok, err = validator.validate_stock(stock_text)
                    if not ok:
                        return False, err
                    new_stock = int(stock_text.strip())
                    loans = db_manager.scalar(
                        "SELECT COUNT(*) FROM user_book WHERE BookId = ? AND BorrowState = 1", (bid,)
                    )
                    reserved = db_manager.scalar(
                        "SELECT COUNT(*) FROM user_book WHERE BookId = ? AND BookingState > 0", (bid,)
                    )
                    if new_stock < loans:
                        return False, f"Stock cannot be lower than the {loans} copies currently on loan."
                    if new_stock < reserved:
                        return False, f"Stock cannot be lower than the {reserved} pending reservations."
                    assignments += ["NumStorage = ?", "NumCanBorrow = ?"]
                    params += [new_stock, new_stock - loans]
                    changed.append("stock")
                if not assignments:
                    return False, "No changes were provided."
                assignments.append("UpdateTime = CURRENT_TIMESTAMP")
                db_manager.execute_update(
                    f"UPDATE book SET {', '.join(assignments)} WHERE BookId = ?",
                    tuple(params + [bid]),
                )
        except DatabaseOperationError:
            return False, "Update failed because of a database error."
        log_operation("BOOK_UPDATE", self._operator(), f"Updated book {bid}: {', '.join(changed)}")
        return True, f"Book {bid} updated successfully. Changed: {', '.join(changed)}."

    def delete_book(self, book_id):
        bid = clean_text(book_id)
        if bid is None or self.get_book_by_id(bid) is None:
            return False, f"No book found with ID '{bid}'."
        try:
            with db_manager.lock:
                records = db_manager.scalar("SELECT COUNT(*) FROM user_book WHERE BookId = ?", (bid,))
                if records:
                    return False, (f"Book {bid} has {records} circulation record(s) and cannot be deleted. "
                                   "Only books without circulation records can be removed.")
                db_manager.execute_update("DELETE FROM book WHERE BookId = ?", (bid,))
        except DatabaseOperationError:
            return False, "Deletion failed because of a database error."
        log_operation("BOOK_DELETE", self._operator(), f"Deleted book {bid}")
        return True, f"Book {bid} has been deleted."

    def search_by_title(self, keyword) -> list:
        kw = clean_text(keyword)
        if kw is None:
            return []
        escaped = kw.replace("!", "!!").replace("%", "!%").replace("_", "!_")
        return self._query_books(
            "SELECT * FROM book WHERE BookName LIKE ? ESCAPE '!' ORDER BY BookName",
            (f"%{escaped}%",),
        )

    def search_by_author(self, author) -> list:
        value = clean_text(author)
        if value is None:
            return []
        return self._query_books("SELECT * FROM book WHERE Auth = ? ORDER BY BookName", (value,))

    def search_by_category(self, category) -> list:
        value = clean_text(category)
        if value is None:
            return []
        return self._query_books("SELECT * FROM book WHERE Category = ? ORDER BY BookName", (value,))

    def search_by_id(self, book_id) -> list:
        book = self.get_book_by_id(book_id)
        return [book] if book is not None else []

    def search_by_publisher(self, publisher) -> list:
        value = clean_text(publisher)
        if value is None:
            return []
        return self._query_books("SELECT * FROM book WHERE Publisher = ? ORDER BY BookName", (value,))

    def get_all_books(self) -> list:
        return self._query_books("SELECT * FROM book ORDER BY BookName")

    def count_books(self) -> int:
        try:
            return int(db_manager.scalar("SELECT COUNT(*) FROM book"))
        except DatabaseOperationError:
            return 0

    def get_low_stock_books(self, threshold=LOW_STOCK_THRESHOLD) -> list:
        return self._query_books("SELECT * FROM book WHERE NumStorage < ? ORDER BY NumStorage, BookName",
                                 (threshold,))


book_service = BookService()
