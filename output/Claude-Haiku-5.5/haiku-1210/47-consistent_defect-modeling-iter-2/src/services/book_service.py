"""Book management: add, update, delete, lookup, multi-condition search."""
from models.book import Book
from models.loan import Loan
from services.auth_service import current_operator_id
from utils.database import DatabaseError, db_manager
from utils.logger import log_operation
from utils.validators import validator

BOOK_FIELD_COLUMNS = {
    "book_name": "BookName",
    "author": "Auth",
    "category": "Category",
    "publisher": "Publisher",
    "publish_time": "PublishTime",
    "num_storage": "NumStorage",
}


def _validate_optional_date(value):
    if value in (None, ""):
        return True, ""
    return validator.validate_date(value)


_FIELD_VALIDATORS = {
    "book_name": validator.validate_book_name,
    "author": validator.validate_author,
    "category": validator.validate_category,
    "publisher": validator.validate_publisher,
    "publish_time": _validate_optional_date,
    "num_storage": validator.validate_stock,
}


def _escape_like(text):
    return text.replace("\\", "\\\\").replace("%", "\\%").replace("_", "\\_")


class BookService:
    """Manages books in the `book` table and keeps inventory counters consistent."""

    def get_book_by_id(self, book_id):
        try:
            rows = db_manager.execute_query("SELECT * FROM book WHERE BookId = ?", (book_id,))
        except DatabaseError:
            return None
        return Book.from_row(rows[0]) if rows else None

    def get_all_books(self):
        try:
            rows = db_manager.execute_query("SELECT * FROM book ORDER BY BookName, BookId")
        except DatabaseError:
            return []
        return [Book.from_row(row) for row in rows]

    def add_book(self, book_name, book_id, auth, category=None, publisher=None,
                 publish_time=None, num_storage=0):
        """Add a book with all 7 information items. Returns (success, message)."""
        checks = [
            validator.validate_book_name(book_name),
            validator.validate_book_id(book_id),
            validator.validate_author(auth),
            validator.validate_category(category or ""),
            validator.validate_publisher(publisher or ""),
            _validate_optional_date(publish_time),
            validator.validate_stock(num_storage),
        ]
        for valid, message in checks:
            if not valid:
                return False, message
        stock = int(num_storage)
        try:
            if self.get_book_by_id(book_id) is not None:
                return False, f"Book ID '{book_id}' already exists."
            db_manager.execute_update(
                "INSERT INTO book (BookName, BookId, Auth, Category, Publisher, PublishTime, "
                "NumStorage, NumCanBorrow, NumBookinged) VALUES (?, ?, ?, ?, ?, ?, ?, ?, 0)",
                (book_name, book_id, auth, category or None, publisher or None,
                 publish_time or None, stock, stock),
            )
        except DatabaseError as exc:
            return False, str(exc)
        log_operation("BOOK_ADD", current_operator_id(),
                      f"Added book '{book_id}' ({book_name}), stock={stock}")
        return True, f"Book '{book_name}' (ID: {book_id}) added successfully with stock {stock}."

    def update_book(self, book_id, **changes):
        """Update book fields (keyword names: book_name, author, category, publisher,
        publish_time, num_storage). Keeps available/reserved counters consistent."""
        if not changes:
            return False, "No changes were provided."
        unknown = [key for key in changes if key not in BOOK_FIELD_COLUMNS]
        if unknown:
            return False, f"Unknown field(s): {', '.join(unknown)}."
        for key, value in changes.items():
            valid, message = _FIELD_VALIDATORS[key](value)
            if not valid:
                return False, message
        try:
            with db_manager.transaction() as tx:
                rows = tx.query(
                    "SELECT NumStorage, NumCanBorrow, NumBookinged FROM book WHERE BookId = ?",
                    (book_id,),
                )
                if not rows:
                    return False, f"Book ID '{book_id}' does not exist."
                old_storage = int(rows[0]["NumStorage"] or 0)
                available = int(rows[0]["NumCanBorrow"] or 0)
                booked = int(rows[0]["NumBookinged"] or 0)
                assignments, params = [], []
                for key, value in changes.items():
                    if key == "num_storage":
                        new_storage = int(value)
                        if new_storage < booked:
                            return False, (f"Stock cannot be lower than the {booked} "
                                           f"reservation(s) already in the queue.")
                        new_available = available + (new_storage - old_storage)
                        if new_available < 0:
                            return False, ("Stock cannot be reduced below the number of "
                                           "copies currently on loan.")
                        assignments.append("NumStorage = ?")
                        params.append(new_storage)
                        assignments.append("NumCanBorrow = ?")
                        params.append(new_available)
                    else:
                        assignments.append(f"{BOOK_FIELD_COLUMNS[key]} = ?")
                        params.append(value if value != "" else None)
                assignments.append("UpdateTime = CURRENT_TIMESTAMP")
                tx.update(
                    f"UPDATE book SET {', '.join(assignments)} WHERE BookId = ?",
                    tuple(params + [book_id]),
                )
        except DatabaseError as exc:
            return False, str(exc)
        log_operation("BOOK_UPDATE", current_operator_id(),
                      f"Updated book '{book_id}': {', '.join(changes)}")
        return True, "Book information updated successfully."

    def delete_book(self, book_id):
        """Delete a book. Only books with no circulation records can be deleted."""
        try:
            with db_manager.transaction() as tx:
                rows = tx.query("SELECT BookName FROM book WHERE BookId = ?", (book_id,))
                if not rows:
                    return False, f"Book ID '{book_id}' does not exist."
                records = tx.query("SELECT COUNT(*) AS cnt FROM user_book WHERE BookId = ?", (book_id,))
                if int(records[0]["cnt"]) > 0:
                    return False, ("This book has circulation records and cannot be deleted. "
                                   "Keep it, or update its stock instead.")
                tx.update("DELETE FROM book WHERE BookId = ?", (book_id,))
        except DatabaseError as exc:
            return False, str(exc)
        log_operation("BOOK_DELETE", current_operator_id(), f"Deleted book '{book_id}'")
        return True, f"Book '{book_id}' has been deleted."

    def search_books(self, title=None, author=None, category=None, book_id=None, publisher=None):
        """Multi-condition search (conditions are combined with AND).

        title: fuzzy (partial) match; author, category, publisher, book_id: exact match.
        """
        conditions, params = [], []
        if title:
            conditions.append("BookName LIKE ? ESCAPE '\\'")
            params.append(f"%{_escape_like(title)}%")
        if author:
            conditions.append("Auth = ?")
            params.append(author)
        if category:
            conditions.append("Category = ?")
            params.append(category)
        if publisher:
            conditions.append("Publisher = ?")
            params.append(publisher)
        if book_id:
            conditions.append("BookId = ?")
            params.append(book_id)
        if not conditions:
            return self.get_all_books()
        sql = f"SELECT * FROM book WHERE {' AND '.join(conditions)} ORDER BY BookName, BookId"
        try:
            rows = db_manager.execute_query(sql, tuple(params))
        except DatabaseError:
            return []
        return [Book.from_row(row) for row in rows]

    def get_book_status(self, book_id):
        """Return {'book': Book, 'loans': [Loan], 'reservations': [Loan]} or None."""
        book = self.get_book_by_id(book_id)
        if book is None:
            return None
        try:
            rows = db_manager.execute_query(
                "SELECT ub.*, b.BookName AS BookName FROM user_book ub "
                "JOIN book b ON b.BookId = ub.BookId "
                "WHERE ub.BookId = ? AND (ub.BorrowState = 1 OR ub.BookingState > 0) "
                "ORDER BY ub.BookingState, ub.BorrowTime, ub.RecordId",
                (book_id,),
            )
        except DatabaseError:
            rows = []
        loans = [Loan.from_row(row) for row in rows]
        return {
            "book": book,
            "loans": [loan for loan in loans if loan.borrow_state],
            "reservations": [loan for loan in loans if not loan.borrow_state],
        }


book_service = BookService()
