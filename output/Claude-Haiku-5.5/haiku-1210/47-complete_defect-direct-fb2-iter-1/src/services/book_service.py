"""Book catalogue management, search and status queries."""
from services.auth_service import auth_service
from utils.database import DatabaseError, db_manager
from utils.date_utils import compute_due_date, is_overdue
from utils.logger import log_operation
from utils.validators import clean_text, validator

BOOK_FIELDS = (
    "BookName, BookId, Auth, Category, Publisher, PublishTime, "
    "NumStorage, NumCanBorrow, NumBookinged, CreateTime, UpdateTime"
)


def _escape_like(text):
    return text.replace("!", "!!").replace("%", "!%").replace("_", "!_")


def _actor():
    return auth_service.current_student_id() or "system"


class BookService:
    """Business operations on books. Permission checks happen in the menus."""

    def add_book(self, book_name, book_id, auth, category=None, publisher=None,
                 publish_time=None, num_storage=0):
        """Add a book with all seven data items. Returns (success, message)."""
        checks = (
            validator.validate_book_name(book_name),
            validator.validate_book_id(book_id),
            validator.validate_author(auth),
            validator.validate_category(category),
            validator.validate_publisher(publisher),
            validator.validate_optional_date(publish_time),
        )
        for ok, msg in checks:
            if not ok:
                return False, msg
        quantity_text = "0" if clean_text(num_storage) is None else str(num_storage).strip()
        ok, msg = validator.validate_quantity(quantity_text)
        if not ok:
            return False, msg
        quantity = int(quantity_text)
        bid = clean_text(book_id)
        try:
            if self.get_book_by_id(bid) is not None:
                return False, "This book ID already exists."
            db_manager.execute_update(
                "INSERT INTO book (BookName, BookId, Auth, Category, Publisher, PublishTime, "
                "NumStorage, NumCanBorrow, NumBookinged) VALUES (?, ?, ?, ?, ?, ?, ?, ?, 0)",
                (clean_text(book_name), bid, clean_text(auth), clean_text(category),
                 clean_text(publisher), clean_text(publish_time), quantity, quantity),
            )
        except DatabaseError:
            return False, "Adding the book failed because of a database error."
        log_operation("add_book", _actor(), f"book={bid} stock={quantity}")
        return True, f"Book '{clean_text(book_name)}' ({bid}) added with stock {quantity}."

    def get_book_by_id(self, book_id):
        bid = clean_text(book_id)
        if not bid:
            return None
        try:
            rows = db_manager.execute_query(f"SELECT {BOOK_FIELDS} FROM book WHERE BookId = ?", (bid,))
        except DatabaseError:
            return None
        return rows[0] if rows else None

    def get_all_books(self):
        try:
            return db_manager.execute_query(f"SELECT {BOOK_FIELDS} FROM book ORDER BY BookName, BookId")
        except DatabaseError:
            return []

    def search_books(self, title=None, author=None, category=None, book_id=None, publisher=None):
        """Multi-condition search (all supplied conditions must match).

        title is a fuzzy (partial) match; author, category, book_id and publisher are exact matches.
        """
        conditions, params = [], []
        if clean_text(title):
            conditions.append("BookName LIKE ? ESCAPE '!'")
            params.append(f"%{_escape_like(clean_text(title))}%")
        if clean_text(author):
            conditions.append("Auth = ?")
            params.append(clean_text(author))
        if clean_text(category):
            conditions.append("Category = ?")
            params.append(clean_text(category))
        if clean_text(book_id):
            conditions.append("BookId = ?")
            params.append(clean_text(book_id))
        if clean_text(publisher):
            conditions.append("Publisher = ?")
            params.append(clean_text(publisher))
        sql = f"SELECT {BOOK_FIELDS} FROM book"
        if conditions:
            sql += " WHERE " + " AND ".join(conditions)
        sql += " ORDER BY BookName, BookId"
        try:
            return db_manager.execute_query(sql, params)
        except DatabaseError:
            return []

    def update_book(self, book_id, book_name=None, auth=None, category=None, publisher=None,
                    publish_time=None, num_storage=None):
        """Update book fields. None = unchanged; '' clears an optional field."""
        bid = clean_text(book_id)
        if not bid:
            return False, "Book ID is required."
        updates = {}
        new_stock = None
        if book_name is not None:
            ok, msg = validator.validate_book_name(book_name)
            if not ok:
                return False, msg
            updates["BookName"] = clean_text(book_name)
        if auth is not None:
            ok, msg = validator.validate_author(auth)
            if not ok:
                return False, msg
            updates["Auth"] = clean_text(auth)
        if category is not None:
            ok, msg = validator.validate_category(category)
            if not ok:
                return False, msg
            updates["Category"] = clean_text(category)
        if publisher is not None:
            ok, msg = validator.validate_publisher(publisher)
            if not ok:
                return False, msg
            updates["Publisher"] = clean_text(publisher)
        if publish_time is not None:
            ok, msg = validator.validate_optional_date(publish_time)
            if not ok:
                return False, msg
            updates["PublishTime"] = clean_text(publish_time)
        if num_storage is not None:
            ok, msg = validator.validate_quantity(num_storage)
            if not ok:
                return False, msg
            new_stock = int(str(num_storage).strip())
        try:
            with db_manager.transaction() as conn:
                row = conn.execute("SELECT NumStorage, NumCanBorrow FROM book WHERE BookId = ?", (bid,)).fetchone()
                if row is None:
                    return False, "Book does not exist."
                old_stock, old_available = row
                if new_stock is not None:
                    updates["NumStorage"] = new_stock
                    # keep available copies consistent with the new stock level
                    updates["NumCanBorrow"] = max(0, min(old_available + (new_stock - old_stock), new_stock))
                if not updates:
                    return False, "No changes were provided."
                assignments = ", ".join(f"{column} = ?" for column in updates)
                conn.execute(
                    f"UPDATE book SET {assignments}, UpdateTime = CURRENT_TIMESTAMP WHERE BookId = ?",
                    tuple(updates.values()) + (bid,),
                )
        except DatabaseError:
            return False, "Update failed because of a database error."
        log_operation("update_book", _actor(), f"book={bid} fields={','.join(updates)}")
        return True, f"Book {bid} updated successfully. Changes have been saved."

    def delete_book(self, book_id):
        """Delete a book that has no active loans. Returns (success, message)."""
        book = self.get_book_by_id(book_id)
        if book is None:
            return False, "Book does not exist."
        bid = book["BookId"]
        try:
            with db_manager.transaction() as conn:
                active = conn.execute(
                    "SELECT COUNT(*) FROM user_book WHERE BookId = ? AND BorrowState = 1", (bid,)
                ).fetchone()[0]
                if active:
                    return False, f"Cannot delete: {active} copy(ies) are currently on loan."
                conn.execute("DELETE FROM user_book WHERE BookId = ?", (bid,))
                conn.execute("DELETE FROM book WHERE BookId = ?", (bid,))
        except DatabaseError:
            return False, "Deletion failed because of a database error."
        log_operation("delete_book", _actor(), f"book={bid}")
        return True, f"Book '{book['BookName']}' ({bid}) has been deleted."

    def get_book_status(self, book_id):
        """Return book details, active loans (with due dates) and the reservation queue."""
        book = self.get_book_by_id(book_id)
        if book is None:
            return None
        bid = book["BookId"]
        try:
            loans = db_manager.execute_query(
                "SELECT ub.StudentId, u.Name, ub.BorrowTime FROM user_book ub "
                "JOIN user u ON u.StudentId = ub.StudentId "
                "WHERE ub.BookId = ? AND ub.BorrowState = 1 ORDER BY ub.BorrowTime, ub.RecordId",
                (bid,),
            )
            queue = db_manager.execute_query(
                "SELECT ub.BookingState AS QueueNumber, ub.StudentId, u.Name, ub.BorrowTime AS RequestDate "
                "FROM user_book ub JOIN user u ON u.StudentId = ub.StudentId "
                "WHERE ub.BookId = ? AND ub.BorrowState = 0 AND ub.BookingState > 0 "
                "ORDER BY ub.BookingState",
                (bid,),
            )
        except DatabaseError:
            return None
        for loan in loans:
            loan["DueDate"] = compute_due_date(loan["BorrowTime"])
            loan["Overdue"] = is_overdue(loan["BorrowTime"])
        return {"book": book, "loans": loans, "reservations": queue}


book_service = BookService()
