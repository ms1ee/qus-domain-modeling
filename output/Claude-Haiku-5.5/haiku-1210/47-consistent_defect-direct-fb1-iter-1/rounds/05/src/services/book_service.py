"""Book catalogue management, inventory maintenance and search."""
from services.auth_service import auth_service
from utils.database import BusinessError, DatabaseError, db_manager
from utils.logger import log_operation
from utils.validators import clean_text, validator

BOOK_COLUMNS = (
    "BookName, BookId, Auth, Category, Publisher, PublishTime, "
    "NumStorage, NumCanBorrow, NumBookinged, CreateTime, UpdateTime"
)


def sync_reservations(conn, book_id):
    """Renumber a book's reservation queue 1..n and refresh NumBookinged.

    Must be called inside a transaction with the given connection.
    """
    rows = conn.execute(
        "SELECT RecordId FROM user_book WHERE BookId = ? AND BookingState > 0 "
        "ORDER BY BookingState, RecordId",
        (book_id,),
    ).fetchall()
    for position, row in enumerate(rows, start=1):
        conn.execute(
            "UPDATE user_book SET BookingState = ? WHERE RecordId = ?",
            (position, row["RecordId"]),
        )
    conn.execute(
        "UPDATE book SET NumBookinged = ? WHERE BookId = ?",
        (len(rows), book_id),
    )


class BookService:
    """CRUD and search operations for books."""

    def add_book(self, book_name, book_id, auth, category=None, publisher=None,
                 publish_time=None, num_storage=0):
        """Add a book. Returns (success, message)."""
        name = clean_text(book_name)
        bid = clean_text(book_id)
        author = clean_text(auth)
        cat = clean_text(category)
        pub = clean_text(publisher)
        pt = clean_text(publish_time)
        stock_text = clean_text(num_storage) or "0"

        checks = [
            validator.validate_book_name(name),
            validator.validate_book_id(bid),
            validator.validate_author(author),
            validator.validate_category(cat),
            validator.validate_publisher(pub),
            validator.validate_non_negative_int(stock_text),
        ]
        for ok, error in checks:
            if not ok:
                return False, error
        if pt:
            ok, error = validator.validate_date(pt)
            if not ok:
                return False, error
        stock = int(stock_text)

        try:
            with db_manager.transaction() as conn:
                if conn.execute("SELECT 1 FROM book WHERE BookId = ?", (bid,)).fetchone():
                    raise BusinessError(f"Book ID '{bid}' already exists. Book IDs must be unique.")
                conn.execute(
                    "INSERT INTO book (BookName, BookId, Auth, Category, Publisher, PublishTime, "
                    "NumStorage, NumCanBorrow, NumBookinged) VALUES (?, ?, ?, ?, ?, ?, ?, ?, 0)",
                    (name, bid, author, cat or None, pub or None, pt or None, stock, stock),
                )
        except (BusinessError, DatabaseError) as exc:
            return False, str(exc)
        log_operation("add_book", auth_service.actor_id(),
                      f"Added book {bid} '{name}' with stock {stock}")
        return True, f"Book '{name}' added successfully."

    def get_book_by_id(self, book_id):
        """Return the book dict for book_id, or None."""
        bid = clean_text(book_id)
        try:
            rows = db_manager.execute_query(
                f"SELECT {BOOK_COLUMNS} FROM book WHERE BookId = ?", (bid,)
            )
        except DatabaseError:
            return None
        return rows[0] if rows else None

    def get_all_books(self):
        try:
            return db_manager.execute_query(f"SELECT {BOOK_COLUMNS} FROM book ORDER BY BookName, BookId")
        except DatabaseError:
            return []

    def update_book(self, book_id, book_name=None, auth=None, category=None,
                    publisher=None, publish_time=None):
        """Update the given fields (None keeps the current value). Returns (success, message)."""
        bid = clean_text(book_id)
        if self.get_book_by_id(bid) is None:
            return False, "Book not found."
        fields = {}
        if book_name is not None:
            value = clean_text(book_name)
            ok, error = validator.validate_book_name(value)
            if not ok:
                return False, error
            fields["BookName"] = value
        if auth is not None:
            value = clean_text(auth)
            ok, error = validator.validate_author(value)
            if not ok:
                return False, error
            fields["Auth"] = value
        if category is not None:
            value = clean_text(category)
            ok, error = validator.validate_category(value)
            if not ok:
                return False, error
            fields["Category"] = value or None
        if publisher is not None:
            value = clean_text(publisher)
            ok, error = validator.validate_publisher(value)
            if not ok:
                return False, error
            fields["Publisher"] = value or None
        if publish_time is not None:
            value = clean_text(publish_time)
            if value:
                ok, error = validator.validate_date(value)
                if not ok:
                    return False, error
            fields["PublishTime"] = value or None
        if not fields:
            return False, "No changes were provided."

        assignments = [f"{column} = ?" for column in fields]
        assignments.append("UpdateTime = CURRENT_TIMESTAMP")
        params = list(fields.values()) + [bid]
        try:
            db_manager.execute_update(
                f"UPDATE book SET {', '.join(assignments)} WHERE BookId = ?", tuple(params)
            )
        except DatabaseError as exc:
            return False, str(exc)
        log_operation("update_book", auth_service.actor_id(),
                      f"Updated book {bid}: {', '.join(fields)}")
        return True, "Book information updated successfully."

    def update_stock(self, book_id, new_stock):
        """Set total stock and adjust the available quantity. Returns (success, message)."""
        bid = clean_text(book_id)
        text = clean_text(new_stock)
        ok, error = validator.validate_non_negative_int(text)
        if not ok:
            return False, error
        new_total = int(text)
        try:
            with db_manager.transaction() as conn:
                row = conn.execute(
                    "SELECT NumStorage, NumCanBorrow, NumBookinged FROM book WHERE BookId = ?",
                    (bid,),
                ).fetchone()
                if row is None:
                    raise BusinessError("Book not found.")
                on_loan = row["NumStorage"] - row["NumCanBorrow"]
                if new_total < on_loan:
                    raise BusinessError(f"Stock cannot be lower than the {on_loan} copies currently on loan.")
                if new_total < row["NumBookinged"]:
                    raise BusinessError(f"Stock cannot be lower than the {row['NumBookinged']} active reservations.")
                conn.execute(
                    "UPDATE book SET NumStorage = ?, NumCanBorrow = ?, UpdateTime = CURRENT_TIMESTAMP "
                    "WHERE BookId = ?",
                    (new_total, new_total - on_loan, bid),
                )
        except (BusinessError, DatabaseError) as exc:
            return False, str(exc)
        log_operation("update_stock", auth_service.actor_id(),
                      f"Book {bid} stock set to {new_total}")
        return True, f"Stock of book {bid} updated to {new_total}."

    def delete_book(self, book_id):
        """Delete a book that has no circulation records. Returns (success, message)."""
        bid = clean_text(book_id)
        try:
            with db_manager.transaction() as conn:
                if conn.execute("SELECT 1 FROM book WHERE BookId = ?", (bid,)).fetchone() is None:
                    raise BusinessError("Book not found.")
                count = conn.execute(
                    "SELECT COUNT(*) FROM user_book WHERE BookId = ?", (bid,)
                ).fetchone()[0]
                if count:
                    raise BusinessError("This book has circulation records and cannot be deleted.")
                conn.execute("DELETE FROM book WHERE BookId = ?", (bid,))
        except (BusinessError, DatabaseError) as exc:
            return False, str(exc)
        log_operation("delete_book", auth_service.actor_id(), f"Deleted book {bid}")
        return True, f"Book {bid} deleted."

    def search_books(self, title=None, author=None, category=None, book_id=None, publisher=None):
        """Search with any combination of conditions (AND). Title is a fuzzy match."""
        clauses, params = [], []
        if clean_text(title):
            clauses.append("BookName LIKE ?")
            params.append(f"%{clean_text(title)}%")
        if clean_text(author):
            clauses.append("Auth = ?")
            params.append(clean_text(author))
        if clean_text(category):
            clauses.append("Category = ?")
            params.append(clean_text(category))
        if clean_text(book_id):
            clauses.append("BookId = ?")
            params.append(clean_text(book_id))
        if clean_text(publisher):
            clauses.append("Publisher = ?")
            params.append(clean_text(publisher))
        sql = f"SELECT {BOOK_COLUMNS} FROM book"
        if clauses:
            sql += " WHERE " + " AND ".join(clauses)
        sql += " ORDER BY BookName, BookId"
        try:
            return db_manager.execute_query(sql, params)
        except DatabaseError:
            return []

    def get_book_status(self, book_id):
        """Return {'book', 'loans', 'reservations'} for a book, or None if not found."""
        bid = clean_text(book_id)
        book = self.get_book_by_id(bid)
        if book is None:
            return None
        try:
            loans = db_manager.execute_query(
                "SELECT StudentId, BorrowTime FROM user_book WHERE BookId = ? AND BorrowState = 1 "
                "ORDER BY BorrowTime",
                (bid,),
            )
            reservations = db_manager.execute_query(
                "SELECT StudentId, BookingState AS QueuePosition, BorrowTime AS ReservedOn "
                "FROM user_book WHERE BookId = ? AND BookingState > 0 ORDER BY BookingState",
                (bid,),
            )
        except DatabaseError:
            return None
        return {"book": book, "loans": loans, "reservations": reservations}


book_service = BookService()
