"""Book information management service."""
from models.book import Book
from services.auth_service import auth_service
from services.circulation_utils import count_book_loans
from config.settings import LOW_STOCK_THRESHOLD
from utils.database import DatabaseError, TransactionAbort, db_manager, fetch_one
from utils.logger import log_operation
from utils.validators import validator


def _clean(value):
    if value is None:
        return None
    text = str(value).strip()
    return text if text else None


def _escape_like(text):
    return text.replace("\\", "\\\\").replace("%", "\\%").replace("_", "\\_")


class BookService:
    """CRUD, search and inventory operations for books."""

    def add_book(
        self,
        book_name,
        book_id,
        auth,
        category=None,
        publisher=None,
        publish_time=None,
        num_storage=0,
    ):
        bid = "" if book_id is None else str(book_id).strip()
        checks = [
            validator.validate_book_name(book_name),
            validator.validate_book_id(bid),
            validator.validate_author(auth),
            validator.validate_category(category),
            validator.validate_publisher(publisher),
        ]
        for ok, err in checks:
            if not ok:
                return False, err
        pt = _clean(publish_time)
        if pt is not None:
            ok, err = validator.validate_date(pt)
            if not ok:
                return False, err
        ok, err = validator.validate_stock("0" if num_storage is None else num_storage)
        if not ok:
            return False, err
        stock = int("0" if num_storage is None else str(num_storage).strip())
        if self.get_book_by_id(bid) is not None:
            return False, f"Book ID {bid} already exists. Use the update function to modify it."
        try:
            db_manager.execute_update(
                "INSERT INTO book (BookName, BookId, Auth, Category, Publisher, PublishTime, "
                "NumStorage, NumCanBorrow, NumBookinged) VALUES (?, ?, ?, ?, ?, ?, ?, ?, 0)",
                (
                    str(book_name).strip(),
                    bid,
                    str(auth).strip(),
                    _clean(category),
                    _clean(publisher),
                    pt,
                    stock,
                    stock,
                ),
            )
        except DatabaseError:
            return False, "Adding the book failed due to a database error."
        log_operation("ADD_BOOK", auth_service.current_user, f"book={bid} title={str(book_name).strip()}")
        return True, f"Book '{str(book_name).strip()}' (ID {bid}) added with stock {stock}."

    def get_book_by_id(self, book_id):
        bid = "" if book_id is None else str(book_id).strip()
        if not bid:
            return None
        try:
            rows = db_manager.execute_query("SELECT * FROM book WHERE BookId = ?", (bid,))
        except DatabaseError:
            return None
        return Book.from_row(rows[0]) if rows else None

    def get_all_books(self):
        try:
            rows = db_manager.execute_query("SELECT * FROM book ORDER BY BookId")
        except DatabaseError:
            return []
        return [Book.from_row(r) for r in rows]

    def search_books(self, title=None, author=None, category=None, book_id=None, publisher=None):
        """Multi-condition search. Title is fuzzy; other fields are exact matches."""
        conditions, params = [], []
        if title and title.strip():
            conditions.append("BookName LIKE ? ESCAPE '\\'")
            params.append(f"%{_escape_like(title.strip())}%")
        if author and author.strip():
            conditions.append("Auth = ?")
            params.append(author.strip())
        if category and category.strip():
            conditions.append("Category = ?")
            params.append(category.strip())
        if book_id and book_id.strip():
            conditions.append("BookId = ?")
            params.append(book_id.strip())
        if publisher and publisher.strip():
            conditions.append("Publisher = ?")
            params.append(publisher.strip())
        sql = "SELECT * FROM book"
        if conditions:
            sql += " WHERE " + " AND ".join(conditions)
        sql += " ORDER BY BookId"
        try:
            rows = db_manager.execute_query(sql, tuple(params))
        except DatabaseError:
            return []
        return [Book.from_row(r) for r in rows]

    def update_book(
        self,
        book_id,
        book_name=None,
        auth=None,
        category=None,
        publisher=None,
        publish_time=None,
        num_storage=None,
    ):
        bid = "" if book_id is None else str(book_id).strip()
        if book_name is not None:
            ok, err = validator.validate_book_name(book_name)
            if not ok:
                return False, err
        if auth is not None:
            ok, err = validator.validate_author(auth)
            if not ok:
                return False, err
        if category is not None:
            ok, err = validator.validate_category(category)
            if not ok:
                return False, err
        if publisher is not None:
            ok, err = validator.validate_publisher(publisher)
            if not ok:
                return False, err
        if publish_time is not None and _clean(publish_time) is not None:
            ok, err = validator.validate_date(publish_time)
            if not ok:
                return False, err
        if num_storage is not None:
            ok, err = validator.validate_stock(num_storage)
            if not ok:
                return False, err
        try:
            with db_manager.transaction() as conn:
                book = fetch_one(conn, "SELECT * FROM book WHERE BookId = ?", (bid,))
                if book is None:
                    raise TransactionAbort("Book not found.")
                sets, params = [], []
                if book_name is not None:
                    sets.append("BookName = ?")
                    params.append(book_name.strip())
                if auth is not None:
                    sets.append("Auth = ?")
                    params.append(auth.strip())
                if category is not None:
                    sets.append("Category = ?")
                    params.append(_clean(category))
                if publisher is not None:
                    sets.append("Publisher = ?")
                    params.append(_clean(publisher))
                if publish_time is not None:
                    sets.append("PublishTime = ?")
                    params.append(_clean(publish_time))
                if num_storage is not None:
                    new_stock = int(str(num_storage).strip())
                    on_loan = int(book["NumStorage"]) - int(book["NumCanBorrow"])
                    if new_stock < on_loan:
                        raise TransactionAbort(
                            f"Stock cannot be lower than the {on_loan} copies currently on loan."
                        )
                    sets.append("NumStorage = ?")
                    params.append(new_stock)
                    sets.append("NumCanBorrow = ?")
                    params.append(new_stock - on_loan)
                if not sets:
                    raise TransactionAbort("No changes were specified.")
                sets.append("UpdateTime = CURRENT_TIMESTAMP")
                params.append(bid)
                conn.execute(f"UPDATE book SET {', '.join(sets)} WHERE BookId = ?", tuple(params))
        except TransactionAbort as exc:
            return False, str(exc)
        except (DatabaseError, ValueError):
            return False, "Update failed due to a database error."
        log_operation("UPDATE_BOOK", auth_service.current_user, f"book={bid}")
        return True, f"Book {bid} updated successfully."

    def delete_book(self, book_id):
        """Delete a book. Only books with no loans and no reservations may be deleted."""
        bid = "" if book_id is None else str(book_id).strip()
        ok, err = validator.validate_book_id(bid)
        if not ok:
            return False, err
        try:
            with db_manager.transaction() as conn:
                book = fetch_one(conn, "SELECT BookName FROM book WHERE BookId = ?", (bid,))
                if book is None:
                    raise TransactionAbort(f"Book {bid} does not exist.")
                if count_book_loans(conn, bid) > 0:
                    raise TransactionAbort(
                        "This book is currently on loan and cannot be deleted."
                    )
                queued = fetch_one(
                    conn,
                    "SELECT 1 AS x FROM user_book WHERE BookId = ? AND BookingState > 0 LIMIT 1",
                    (bid,),
                )
                if queued is not None:
                    raise TransactionAbort("This book has active reservations and cannot be deleted.")
                conn.execute("DELETE FROM user_book WHERE BookId = ?", (bid,))
                conn.execute("DELETE FROM book WHERE BookId = ?", (bid,))
        except TransactionAbort as exc:
            return False, str(exc)
        except DatabaseError:
            return False, "Deletion failed due to a database error."
        log_operation("DELETE_BOOK", auth_service.current_user, f"book={bid}")
        return True, f"Book {bid} has been deleted."

    def count_books(self):
        rows = db_manager.execute_query("SELECT COUNT(*) AS n FROM book")
        return int(rows[0]["n"])

    def get_low_stock_books(self, threshold=LOW_STOCK_THRESHOLD):
        try:
            rows = db_manager.execute_query(
                "SELECT * FROM book WHERE NumStorage < ? ORDER BY NumStorage, BookId",
                (threshold,),
            )
        except DatabaseError:
            return []
        return [Book.from_row(r) for r in rows]


book_service = BookService()
