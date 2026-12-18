"""Book catalogue management and inventory maintenance."""
from models.entities import Book
from services.common import DB_ERROR_MSG, clean, current_actor
from utils.database import DatabaseError, ServiceError, db_manager
from utils.logger import log_operation
from utils.validators import validator


class BookService:
    """CRUD and search operations for books."""

    def add_book(self, book_name, book_id, auth, category=None, publisher=None,
                 publish_time=None, num_storage=0):
        name = clean(book_name)
        bid = clean(book_id)
        author = clean(auth)
        cat = clean(category) or None
        pub = clean(publisher) or None
        ptime = clean(publish_time) or None
        stock_text = clean(num_storage) or "0"

        checks = [
            validator.validate_book_name(name),
            validator.validate_book_id(bid),
            validator.validate_author(author),
            validator.validate_category(cat),
            validator.validate_publisher(pub),
        ]
        if ptime is not None:
            checks.append(validator.validate_date(ptime))
        checks.append(validator.validate_stock(stock_text))
        for ok, msg in checks:
            if not ok:
                return False, msg

        stock = int(stock_text)
        try:
            if self.get_book_by_id(bid) is not None:
                return False, "A book with this ID already exists."
            db_manager.execute_update(
                "INSERT INTO book (BookName, BookId, Auth, Category, Publisher, PublishTime, "
                "NumStorage, NumCanBorrow, NumBookinged) VALUES (?, ?, ?, ?, ?, ?, ?, ?, 0)",
                (name, bid, author, cat, pub, ptime, stock, stock),
            )
        except DatabaseError:
            return False, DB_ERROR_MSG
        log_operation("BOOK_ADD", current_actor(), f"added book {bid} '{name}' stock={stock}")
        return True, f"Book '{name}' ({bid}) added successfully with {stock} copies in stock."

    def get_book_by_id(self, book_id):
        bid = clean(book_id)
        if not bid:
            return None
        try:
            rows = db_manager.execute_query("SELECT * FROM book WHERE BookId = ?", (bid,))
        except DatabaseError:
            return None
        return Book.from_row(rows[0]) if rows else None

    def get_all_books(self) -> list[Book]:
        try:
            rows = db_manager.execute_query("SELECT * FROM book ORDER BY BookName")
        except DatabaseError:
            return []
        return [Book.from_row(row) for row in rows]

    def search_books(self, title=None, author=None, category=None, book_id=None, publisher=None):
        """Multi-condition search. Title is fuzzy; other criteria are exact. Conditions are ANDed."""
        conditions, params = [], []
        if clean(title):
            conditions.append("BookName LIKE ?")
            params.append(f"%{clean(title)}%")
        if clean(author):
            conditions.append("Auth = ?")
            params.append(clean(author))
        if clean(category):
            conditions.append("Category = ?")
            params.append(clean(category))
        if clean(book_id):
            conditions.append("BookId = ?")
            params.append(clean(book_id))
        if clean(publisher):
            conditions.append("Publisher = ?")
            params.append(clean(publisher))
        sql = "SELECT * FROM book"
        if conditions:
            sql += " WHERE " + " AND ".join(conditions)
        sql += " ORDER BY BookName, BookId"
        try:
            rows = db_manager.execute_query(sql, tuple(params))
        except DatabaseError:
            return []
        return [Book.from_row(row) for row in rows]

    def update_book(self, book_id, book_name=None, author=None, category=None, publisher=None,
                    publish_time=None, num_storage=None):
        """Update the given fields; None means 'unchanged'."""
        bid = clean(book_id)
        updates = []  # (SQL assignment, value)

        if book_name is not None:
            value = clean(book_name)
            ok, msg = validator.validate_book_name(value)
            if not ok:
                return False, msg
            updates.append(("BookName = ?", value))
        if author is not None:
            value = clean(author)
            ok, msg = validator.validate_author(value)
            if not ok:
                return False, msg
            updates.append(("Auth = ?", value))
        if category is not None:
            value = clean(category) or None
            ok, msg = validator.validate_category(value)
            if not ok:
                return False, msg
            updates.append(("Category = ?", value))
        if publisher is not None:
            value = clean(publisher) or None
            ok, msg = validator.validate_publisher(value)
            if not ok:
                return False, msg
            updates.append(("Publisher = ?", value))
        if publish_time is not None:
            value = clean(publish_time) or None
            if value is not None:
                ok, msg = validator.validate_date(value)
                if not ok:
                    return False, msg
            updates.append(("PublishTime = ?", value))
        if num_storage is not None:
            text = clean(num_storage)
            ok, msg = validator.validate_stock(text)
            if not ok:
                return False, msg
            stock = int(text)
            updates.append(("NumStorage = ?", stock))
            updates.append(("NumCanBorrow = ?", stock))

        if not updates:
            return False, "No changes were provided."

        assignments = [fragment for fragment, _ in updates] + ["UpdateTime = CURRENT_TIMESTAMP"]
        params = tuple([value for _, value in updates] + [bid])
        try:
            with db_manager.transaction() as conn:
                exists = conn.execute("SELECT 1 FROM book WHERE BookId = ?", (bid,)).fetchone()
                if exists is None:
                    raise ServiceError("Book not found.")
                conn.execute(
                    f"UPDATE book SET {', '.join(assignments)} WHERE BookId = ?", params
                )
        except ServiceError as exc:
            return False, str(exc)
        except DatabaseError:
            return False, DB_ERROR_MSG
        changed = ", ".join(fragment.split(" =")[0] for fragment, _ in updates)
        log_operation("BOOK_UPDATE", current_actor(), f"updated book {bid}: {changed}")
        return True, "Book information updated successfully. Changes have been saved."

    def delete_book(self, book_id):
        """Delete a book. Only books with no circulation records can be deleted."""
        bid = clean(book_id)
        try:
            with db_manager.transaction() as conn:
                if conn.execute("SELECT 1 FROM book WHERE BookId = ?", (bid,)).fetchone() is None:
                    raise ServiceError("Book not found.")
                records = conn.execute(
                    "SELECT COUNT(*) FROM user_book WHERE BookId = ?", (bid,)
                ).fetchone()[0]
                if records:
                    raise ServiceError(
                        f"This book has {records} circulation record(s) and cannot be deleted."
                    )
                conn.execute("DELETE FROM book WHERE BookId = ?", (bid,))
        except ServiceError as exc:
            return False, str(exc)
        except DatabaseError:
            return False, DB_ERROR_MSG
        log_operation("BOOK_DELETE", current_actor(), f"deleted book {bid}")
        return True, "Book deleted successfully."

    def get_book_status(self, book_id):
        """Return book details with active loans, reservation queue and totals, or None."""
        bid = clean(book_id)
        book = self.get_book_by_id(bid)
        if book is None:
            return None
        try:
            loans = db_manager.execute_query(
                "SELECT StudentId AS student_id, BorrowTime AS borrow_time FROM user_book "
                "WHERE BookId = ? AND BorrowState = 1 ORDER BY BorrowTime",
                (bid,),
            )
            reservations = db_manager.execute_query(
                "SELECT StudentId AS student_id, BookingState AS queue_no FROM user_book "
                "WHERE BookId = ? AND BookingState > 0 ORDER BY BookingState",
                (bid,),
            )
            total = db_manager.execute_query(
                "SELECT COUNT(*) AS total FROM user_book WHERE BookId = ? AND BookingState = 0",
                (bid,),
            )
        except DatabaseError:
            return None
        return {
            "book": book,
            "active_loans": loans,
            "reservations": reservations,
            "total_circulations": int(total[0]["total"]) if total else 0,
        }


book_service = BookService()
