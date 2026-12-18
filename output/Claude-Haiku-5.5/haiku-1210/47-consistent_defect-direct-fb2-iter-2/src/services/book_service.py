"""Book catalogue management with inventory tracking."""
from config.settings import LOW_STOCK_THRESHOLD
from services.borrow_service import compute_due_date, is_overdue
from services.session import current_operator_id
from utils.database import DatabaseError, db_manager
from utils.logger import log_operation
from utils.validators import validator

UPDATABLE_FIELDS = {
    "book_name": "BookName",
    "auth": "Auth",
    "category": "Category",
    "publisher": "Publisher",
    "publish_time": "PublishTime",
    "num_storage": "NumStorage",
}

FIELD_VALIDATORS = {
    "book_name": validator.validate_book_name,
    "auth": validator.validate_author,
    "category": validator.validate_category,
    "publisher": validator.validate_publisher,
    "publish_time": validator.validate_optional_date,
    "num_storage": validator.validate_non_negative_int,
}


def _clean(value):
    if value is None:
        return None
    text = str(value).strip()
    return text or None


def _like_escape(text):
    return text.replace("\\", "\\\\").replace("%", "\\%").replace("_", "\\_")


def _query(sql, params=()):
    try:
        return db_manager.execute_query(sql, params)
    except DatabaseError:
        return []


class BookService:
    """Book CRUD, multi-condition search and inventory information."""

    def add_book(self, book_name, book_id, auth, category=None, publisher=None,
                 publish_time=None, num_storage=0):
        book_name = (book_name or "").strip()
        book_id = (book_id or "").strip()
        auth = (auth or "").strip()
        category = _clean(category)
        publisher = _clean(publisher)
        publish_time = _clean(publish_time)
        storage_text = "0" if num_storage in (None, "") else str(num_storage).strip()

        for ok, msg in (
            validator.validate_book_name(book_name),
            validator.validate_book_id(book_id),
            validator.validate_author(auth),
            validator.validate_category(category),
            validator.validate_publisher(publisher),
            validator.validate_optional_date(publish_time),
            validator.validate_non_negative_int(storage_text),
        ):
            if not ok:
                return False, msg
        storage = int(storage_text)

        if self.get_book_by_id(book_id) is not None:
            return False, "A book with this ID already exists. Use 'Update book' to change its details or stock."
        try:
            db_manager.execute_update(
                "INSERT INTO book (BookName, BookId, Auth, Category, Publisher, PublishTime, "
                "NumStorage, NumCanBorrow, NumBookinged) VALUES (?, ?, ?, ?, ?, ?, ?, ?, 0)",
                (book_name, book_id, auth, category, publisher, publish_time, storage, storage),
            )
        except DatabaseError:
            return False, "Book could not be saved due to a database error."
        log_operation("add_book", current_operator_id(), f"added book={book_id} title='{book_name}' stock={storage}")
        return True, f"Book '{book_name}' added successfully (ID: {book_id}, stock: {storage})."

    def get_book_by_id(self, book_id):
        rows = _query("SELECT * FROM book WHERE BookId = ?", (book_id,))
        return rows[0] if rows else None

    def get_all_books(self):
        return _query("SELECT * FROM book ORDER BY BookName")

    def count_books(self):
        rows = _query("SELECT COUNT(*) AS n FROM book")
        return rows[0]["n"] if rows else 0

    def search_by_title(self, keyword):
        """Fuzzy match: returns every book whose title contains the keyword."""
        pattern = f"%{_like_escape((keyword or '').strip())}%"
        return _query(
            "SELECT * FROM book WHERE BookName LIKE ? ESCAPE '\\' ORDER BY BookName", (pattern,)
        )

    def search_by_author(self, author):
        return _query("SELECT * FROM book WHERE Auth = ? ORDER BY BookName", ((author or "").strip(),))

    def search_by_category(self, category):
        return _query("SELECT * FROM book WHERE Category = ? ORDER BY BookName", ((category or "").strip(),))

    def search_by_publisher(self, publisher):
        return _query("SELECT * FROM book WHERE Publisher = ? ORDER BY BookName", ((publisher or "").strip(),))

    def search_by_id(self, book_id):
        book = self.get_book_by_id((book_id or "").strip())
        return [book] if book else []

    def update_book(self, book_id, **changes):
        """Update book fields. Blank or None values are ignored (kept unchanged)."""
        if self.get_book_by_id(book_id) is None:
            return False, "Book not found."
        updates = {}
        for key, value in changes.items():
            if key not in UPDATABLE_FIELDS or value is None:
                continue
            text = str(value).strip()
            if text == "":
                continue
            ok, msg = FIELD_VALIDATORS[key](text)
            if not ok:
                return False, msg
            updates[UPDATABLE_FIELDS[key]] = int(text) if key == "num_storage" else text
        if not updates:
            return False, "No changes were provided."
        try:
            with db_manager.transaction() as tx:
                rows = tx.query(
                    "SELECT NumStorage, NumCanBorrow, NumBookinged FROM book WHERE BookId = ?", (book_id,)
                )
                if not rows:
                    return False, "Book not found."
                current = rows[0]
                if "NumStorage" in updates:
                    new_storage = updates["NumStorage"]
                    on_loan = current["NumStorage"] - current["NumCanBorrow"]
                    new_available = current["NumCanBorrow"] + (new_storage - current["NumStorage"])
                    if new_available < 0:
                        return False, f"Stock cannot be lower than the {on_loan} copies currently on loan."
                    if current["NumBookinged"] > new_storage:
                        return False, f"Stock cannot be lower than the {current['NumBookinged']} pending reservation(s)."
                    updates["NumCanBorrow"] = new_available
                assignments = [f"{column} = ?" for column in updates]
                assignments.append("UpdateTime = CURRENT_TIMESTAMP")
                tx.update(
                    f"UPDATE book SET {', '.join(assignments)} WHERE BookId = ?",
                    list(updates.values()) + [book_id],
                )
        except DatabaseError:
            return False, "Update failed due to a database error."
        log_operation("update_book", current_operator_id(), f"book={book_id} fields={','.join(updates)}")
        return True, "Book information updated successfully."

    def delete_book(self, book_id):
        """Delete a book. Only allowed when it has no circulation records."""
        book = self.get_book_by_id(book_id)
        if book is None:
            return False, "Book not found."
        try:
            with db_manager.transaction() as tx:
                count = tx.query("SELECT COUNT(*) AS n FROM user_book WHERE BookId = ?", (book_id,))[0]["n"]
                if count:
                    return False, "This book has circulation records and cannot be deleted."
                tx.update("DELETE FROM book WHERE BookId = ?", (book_id,))
        except DatabaseError:
            return False, "Deletion failed due to a database error."
        log_operation("delete_book", current_operator_id(), f"deleted book={book_id} title='{book['BookName']}'")
        return True, f"Book '{book['BookName']}' deleted successfully."

    def get_book_status(self, book_id):
        """Return book details with current loans and reservation queue, or None."""
        book = self.get_book_by_id((book_id or "").strip())
        if book is None:
            return None
        loans = _query(
            "SELECT ub.StudentId, u.Name, ub.BorrowTime FROM user_book ub "
            "LEFT JOIN user u ON u.StudentId = ub.StudentId "
            "WHERE ub.BookId = ? AND ub.BorrowState = 1 ORDER BY ub.BorrowTime",
            (book["BookId"],),
        )
        for loan in loans:
            loan["DueDate"] = compute_due_date(loan["BorrowTime"])
            loan["Status"] = "OVERDUE" if is_overdue(loan["BorrowTime"]) else "On time"
        reservations = _query(
            "SELECT ub.StudentId, u.Name, ub.BookingState AS QueueNo, ub.BorrowTime AS ReservedOn "
            "FROM user_book ub LEFT JOIN user u ON u.StudentId = ub.StudentId "
            "WHERE ub.BookId = ? AND ub.BookingState > 0 ORDER BY ub.BookingState",
            (book["BookId"],),
        )
        return {
            "book": book,
            "loans": loans,
            "reservations": reservations,
            "on_loan": len(loans),
            "reserved": len(reservations),
        }

    def get_low_stock_books(self, threshold=LOW_STOCK_THRESHOLD):
        return _query(
            "SELECT BookName, BookId, NumStorage FROM book WHERE NumStorage < ? ORDER BY NumStorage, BookName",
            (threshold,),
        )


book_service = BookService()
