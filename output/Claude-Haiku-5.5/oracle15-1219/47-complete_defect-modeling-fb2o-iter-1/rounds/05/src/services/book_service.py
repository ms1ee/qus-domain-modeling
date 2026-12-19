"""Book management: CRUD, search, status queries and inventory maintenance."""
from dataclasses import asdict  # noqa: F401  (re-exported convenience for callers)

from models.entities import Book
from utils.database import BusinessRuleError, DatabaseError, db_manager
from utils.logger import log_operation
from utils.validators import clean, validator


UPDATABLE_COLUMNS = {
    "book_name": "BookName",
    "auth": "Auth",
    "category": "Category",
    "publisher": "Publisher",
    "publish_time": "PublishTime",
    "num_storage": "NumStorage",
}


def _fetch_book(conn, book_id):
    row = conn.execute("SELECT * FROM book WHERE BookId = ?", (book_id,)).fetchone()
    return dict(row) if row else None


def _count(conn, sql, params):
    return conn.execute(sql, params).fetchone()["total"]


class BookService:
    def add_book(self, book_name, book_id, auth, category=None, publisher=None,
                 publish_time=None, num_storage=0):
        """Add a book with all 7 attributes. Returns (success, message)."""
        name = clean(book_name)
        bid = clean(book_id)
        author = clean(auth)
        cat = clean(category) or None
        pub = clean(publisher) or None
        ptime = clean(publish_time) or None

        ok, message = validator.validate_book_name(name)
        if not ok:
            return False, message
        ok, message = validator.validate_book_id(bid)
        if not ok:
            return False, message
        ok, message = validator.validate_author(author)
        if not ok:
            return False, message
        ok, message = validator.validate_category(cat or "")
        if not ok:
            return False, message
        ok, message = validator.validate_publisher(pub or "")
        if not ok:
            return False, message
        if ptime is not None:
            ok, message = validator.validate_date(ptime)
            if not ok:
                return False, message
        try:
            stock = int(num_storage if num_storage not in (None, "") else 0)
        except (TypeError, ValueError):
            return False, "Stock quantity must be a non-negative integer."
        if stock < 0:
            return False, "Stock quantity must be a non-negative integer."
        if self.get_book_by_id(bid) is not None:
            return False, f"Book ID '{bid}' already exists."
        try:
            db_manager.execute_update(
                "INSERT INTO book (BookName, BookId, Auth, Category, Publisher, PublishTime, "
                "NumStorage, NumCanBorrow, NumBookinged) VALUES (?, ?, ?, ?, ?, ?, ?, ?, 0)",
                (name, bid, author, cat, pub, ptime, stock, stock),
            )
        except DatabaseError:
            return False, "Failed to add the book because of a database error."
        log_operation("ADD_BOOK", None, f"book_id={bid} stock={stock}")
        return True, f"Book '{name}' added successfully (ID: {bid}, stock: {stock})."

    def get_book_by_id(self, book_id):
        """Return the Book with exactly this ID, or None."""
        bid = clean(book_id)
        if not bid:
            return None
        books = self._query_books("SELECT * FROM book WHERE BookId = ?", (bid,))
        return books[0] if books else None

    def get_all_books(self):
        return self._query_books("SELECT * FROM book ORDER BY BookId", ())

    def search_by_title(self, keyword):
        """Fuzzy title search: returns all books whose title contains the keyword."""
        return self._query_books(
            "SELECT * FROM book WHERE BookName LIKE ? ESCAPE '\\' ORDER BY BookName",
            (self._like_pattern(clean(keyword)),),
        )

    def search_by_author(self, author):
        return self._query_books("SELECT * FROM book WHERE Auth = ? ORDER BY BookName", (clean(author),))

    def search_by_category(self, category):
        return self._query_books("SELECT * FROM book WHERE Category = ? ORDER BY BookName", (clean(category),))

    def search_by_book_id(self, book_id):
        """Exact search by book ID. Returns a Book or None."""
        return self.get_book_by_id(book_id)

    def search_by_publisher(self, publisher):
        return self._query_books("SELECT * FROM book WHERE Publisher = ? ORDER BY BookName", (clean(publisher),))

    @staticmethod
    def _like_pattern(keyword):
        escaped = keyword.replace("\\", "\\\\").replace("%", "\\%").replace("_", "\\_")
        return f"%{escaped}%"

    def _query_books(self, sql, params):
        try:
            rows = db_manager.execute_query(sql, params)
        except DatabaseError:
            return []
        return [Book.from_row(row) for row in rows]

    def update_book(self, book_id, **changes):
        """Update book attributes. Stock changes keep the available count consistent."""
        bid = clean(book_id)
        unknown = set(changes) - set(UPDATABLE_COLUMNS)
        if unknown:
            return False, f"Unsupported fields: {', '.join(sorted(unknown))}."

        validated = {}
        for key, raw in changes.items():
            text = clean(raw)
            if text == "":
                continue
            if key == "book_name":
                ok, message = validator.validate_book_name(text)
            elif key == "auth":
                ok, message = validator.validate_author(text)
            elif key == "category":
                ok, message = validator.validate_category(text)
            elif key == "publisher":
                ok, message = validator.validate_publisher(text)
            elif key == "publish_time":
                ok, message = validator.validate_date(text)
            else:
                ok, message = validator.validate_stock(text)
            if not ok:
                return False, message
            validated[key] = int(text) if key == "num_storage" else text

        if not validated:
            return False, "No changes were provided."

        new_available = None
        try:
            with db_manager.transaction() as conn:
                row = _fetch_book(conn, bid)
                if row is None:
                    raise BusinessRuleError(f"Book '{bid}' not found.")
                if "num_storage" in validated:
                    new_storage = validated["num_storage"]
                    loaned = row["NumStorage"] - row["NumCanBorrow"]
                    if new_storage < loaned:
                        raise BusinessRuleError(
                            f"Stock cannot be lower than the {loaned} copy(ies) currently on loan."
                        )
                    if new_storage < row["NumBookinged"]:
                        raise BusinessRuleError(
                            f"Stock cannot be lower than the {row['NumBookinged']} pending reservation(s)."
                        )
                    new_available = new_storage - loaned
                assignments, params = [], []
                for key, value in validated.items():
                    assignments.append(f"{UPDATABLE_COLUMNS[key]} = ?")
                    params.append(value)
                if new_available is not None:
                    assignments.append("NumCanBorrow = ?")
                    params.append(new_available)
                assignments.append("UpdateTime = CURRENT_TIMESTAMP")
                params.append(bid)
                conn.execute(f"UPDATE book SET {', '.join(assignments)} WHERE BookId = ?", params)
        except BusinessRuleError as exc:
            return False, str(exc)
        except DatabaseError:
            return False, "Update failed because of a database error."
        log_operation("UPDATE_BOOK", None, f"book_id={bid} fields={','.join(sorted(validated))}")
        return True, f"Book '{bid}' updated successfully. Changed: {', '.join(sorted(validated))}."

    def delete_book(self, book_id):
        """Delete a book. Refused while copies are on loan or reservations are pending."""
        bid = clean(book_id)
        try:
            with db_manager.transaction() as conn:
                row = _fetch_book(conn, bid)
                if row is None:
                    raise BusinessRuleError(f"Book '{bid}' not found.")
                active = _count(conn, "SELECT COUNT(*) AS total FROM user_book WHERE BookId = ? AND BorrowState = 1", (bid,))
                if active:
                    raise BusinessRuleError(f"Cannot delete: {active} copy(ies) are currently on loan.")
                reserved = _count(conn, "SELECT COUNT(*) AS total FROM user_book WHERE BookId = ? AND BookingState > 0", (bid,))
                if reserved:
                    raise BusinessRuleError(f"Cannot delete: {reserved} reservation(s) are pending.")
                conn.execute("DELETE FROM user_book WHERE BookId = ?", (bid,))
                conn.execute("DELETE FROM book WHERE BookId = ?", (bid,))
        except BusinessRuleError as exc:
            return False, str(exc)
        except DatabaseError:
            return False, "Deletion failed because of a database error."
        log_operation("DELETE_BOOK", None, f"book_id={bid}")
        return True, f"Book '{bid}' deleted successfully."

    def get_book_status(self, book_id):
        """Return book details, active loans and the reservation queue, or None."""
        book = self.get_book_by_id(book_id)
        if book is None:
            return None
        try:
            loans = db_manager.execute_query(
                "SELECT ub.StudentId, u.Name, ub.BorrowTime FROM user_book ub "
                "JOIN user u ON u.StudentId = ub.StudentId "
                "WHERE ub.BookId = ? AND ub.BorrowState = 1 ORDER BY ub.BorrowTime",
                (book.book_id,),
            )
            queue = db_manager.execute_query(
                "SELECT ub.StudentId, u.Name, ub.BookingState, ub.BorrowTime FROM user_book ub "
                "JOIN user u ON u.StudentId = ub.StudentId "
                "WHERE ub.BookId = ? AND ub.BookingState > 0 ORDER BY ub.BookingState",
                (book.book_id,),
            )
        except DatabaseError:
            return None
        return {
            "book": book,
            "active_loans": [
                {"student_id": r["StudentId"], "student_name": r["Name"], "borrow_time": r["BorrowTime"]}
                for r in loans
            ],
            "reservations": [
                {"queue": r["BookingState"], "student_id": r["StudentId"],
                 "student_name": r["Name"], "reserved_on": r["BorrowTime"]}
                for r in queue
            ],
        }


book_service = BookService()
