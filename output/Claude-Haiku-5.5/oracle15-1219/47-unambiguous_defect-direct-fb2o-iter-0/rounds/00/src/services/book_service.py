"""Book catalogue management: CRUD, multi-condition search, status and inventory maintenance."""
from utils.database import DB_ERRORS, db_manager, fetch_one
from utils.date_utils import due_date_str, is_overdue
from utils.logger import log_error, log_operation
from utils.validators import clean_text, first_error, validator


def recalculate_reserved_count(conn, book_id):
    """Keep NumBookinged equal to the number of users currently in the reservation queue."""
    row = fetch_one(
        conn,
        "SELECT COUNT(*) AS cnt FROM user_book WHERE BookId = ? AND BookingState > 0",
        (book_id,),
    )
    conn.execute("UPDATE book SET NumBookinged = ? WHERE BookId = ?", (row["cnt"], book_id))


def _none_if_blank(value):
    text = clean_text(value)
    return text if text else None


def _escape_like(text):
    return text.replace("\\", "\\\\").replace("%", "\\%").replace("_", "\\_")


class BookService:
    """Business operations on the book table."""

    def add_book(self, book_name, book_id, auth, category=None, publisher=None, publish_time=None, num_storage=0):
        """Add a new book. Duplicate book IDs are rejected. Returns (success, message)."""
        name = clean_text(book_name)
        bid = clean_text(book_id)
        author = clean_text(auth)
        stock_text = clean_text(num_storage) or "0"
        error = first_error(
            validator.validate_book_title(name),
            validator.validate_book_id(bid),
            validator.validate_author(author),
            validator.validate_category(category),
            validator.validate_publisher(publisher),
            validator.validate_optional_date(publish_time),
            validator.validate_stock(stock_text),
        )
        if error:
            return False, error
        if self.get_book_by_id(bid) is not None:
            return False, f"Book ID {bid} already exists. Use the update function to modify its information."
        stock = int(stock_text)
        ok = db_manager.execute_update(
            "INSERT INTO book (BookName, BookId, Auth, Category, Publisher, PublishTime, "
            "NumStorage, NumCanBorrow, NumBookinged) VALUES (?, ?, ?, ?, ?, ?, ?, ?, 0)",
            (name, bid, author, _none_if_blank(category), _none_if_blank(publisher),
             _none_if_blank(publish_time), stock, stock),
        )
        if not ok:
            return False, "Adding the book failed because of a database error."
        log_operation("add_book", "system", f"Added book {bid} '{name}' (stock {stock})")
        return True, f"Book '{name}' (ID: {bid}) added successfully with {stock} copies."

    def get_book_by_id(self, book_id):
        bid = clean_text(book_id)
        if not bid:
            return None
        rows = db_manager.execute_query("SELECT * FROM book WHERE BookId = ?", (bid,))
        return rows[0] if rows else None

    def get_all_books(self):
        return db_manager.execute_query("SELECT * FROM book ORDER BY BookId")

    def search_books(self, title=None, author=None, category=None, publisher=None, book_id=None):
        """Multi-condition search. Title is a fuzzy match; other fields are exact. Conditions are combined with AND."""
        conditions, params = [], []
        if clean_text(title):
            conditions.append("BookName LIKE ? ESCAPE '\\'")
            params.append(f"%{_escape_like(clean_text(title))}%")
        if clean_text(author):
            conditions.append("Auth = ?")
            params.append(clean_text(author))
        if clean_text(category):
            conditions.append("Category = ?")
            params.append(clean_text(category))
        if clean_text(publisher):
            conditions.append("Publisher = ?")
            params.append(clean_text(publisher))
        if clean_text(book_id):
            conditions.append("BookId = ?")
            params.append(clean_text(book_id))
        if not conditions:
            return self.get_all_books()
        sql = "SELECT * FROM book WHERE " + " AND ".join(conditions) + " ORDER BY BookId"
        return db_manager.execute_query(sql, params)

    def search_by_title(self, keyword):
        return self.search_books(title=keyword)

    def search_by_author(self, author):
        return self.search_books(author=author)

    def search_by_category(self, category):
        return self.search_books(category=category)

    def search_by_publisher(self, publisher):
        return self.search_books(publisher=publisher)

    def search_by_book_id(self, book_id):
        book = self.get_book_by_id(book_id)
        return [book] if book else []

    def update_book(self, book_id, book_name=None, auth=None, category=None, publisher=None,
                    publish_time=None, num_storage=None):
        """Update book fields. None means unchanged. Stock changes adjust available copies accordingly."""
        bid = clean_text(book_id)
        if self.get_book_by_id(bid) is None:
            return False, "Book not found."
        updates = {}
        if book_name is not None:
            ok, message = validator.validate_book_title(book_name)
            if not ok:
                return False, message
            updates["BookName"] = clean_text(book_name)
        if auth is not None:
            ok, message = validator.validate_author(auth)
            if not ok:
                return False, message
            updates["Auth"] = clean_text(auth)
        if category is not None:
            ok, message = validator.validate_category(category)
            if not ok:
                return False, message
            updates["Category"] = _none_if_blank(category)
        if publisher is not None:
            ok, message = validator.validate_publisher(publisher)
            if not ok:
                return False, message
            updates["Publisher"] = _none_if_blank(publisher)
        if publish_time is not None:
            ok, message = validator.validate_optional_date(publish_time)
            if not ok:
                return False, message
            updates["PublishTime"] = _none_if_blank(publish_time)
        new_stock = None
        if num_storage is not None:
            ok, message = validator.validate_stock(num_storage)
            if not ok:
                return False, message
            new_stock = int(clean_text(num_storage))
            updates["NumStorage"] = new_stock
        if not updates:
            return False, "No changes were provided."
        try:
            with db_manager.transaction() as conn:
                if new_stock is not None:
                    current = fetch_one(conn, "SELECT NumStorage, NumCanBorrow FROM book WHERE BookId = ?", (bid,))
                    delta = new_stock - int(current["NumStorage"])
                    updates["NumCanBorrow"] = max(0, min(int(current["NumCanBorrow"]) + delta, new_stock))
                assignments = ", ".join(f"{column} = ?" for column in updates)
                conn.execute(
                    f"UPDATE book SET {assignments}, UpdateTime = CURRENT_TIMESTAMP WHERE BookId = ?",
                    list(updates.values()) + [bid],
                )
        except DB_ERRORS as exc:
            log_error("update_book", str(exc))
            return False, "Update failed because of a database error."
        log_operation("update_book", "system", f"Updated book {bid}: {', '.join(updates)}")
        return True, f"Book {bid} updated successfully. Changes confirmed in the database."

    def delete_book(self, book_id):
        """Delete a book. Books on loan or with reservations cannot be deleted."""
        bid = clean_text(book_id)
        if self.get_book_by_id(bid) is None:
            return False, "Book not found."
        try:
            with db_manager.transaction() as conn:
                active = fetch_one(
                    conn,
                    "SELECT COUNT(*) AS cnt FROM user_book WHERE BookId = ? "
                    "AND (BorrowState = 1 OR BookingState > 0)",
                    (bid,),
                )
                if active["cnt"] > 0:
                    return False, "This book is currently on loan or has reservations and cannot be deleted."
                conn.execute("DELETE FROM user_book WHERE BookId = ?", (bid,))
                conn.execute("DELETE FROM book WHERE BookId = ?", (bid,))
        except DB_ERRORS as exc:
            log_error("delete_book", str(exc))
            return False, "Deletion failed because of a database error."
        log_operation("delete_book", "system", f"Deleted book {bid}")
        return True, f"Book {bid} has been deleted."

    def get_book_status(self, book_id):
        """Return book details with its current loans and reservation queue, or None."""
        book = self.get_book_by_id(book_id)
        if book is None:
            return None
        rows = db_manager.execute_query(
            "SELECT ub.StudentId, u.Name, ub.BorrowTime, ub.BorrowState, ub.BookingState "
            "FROM user_book ub JOIN user u ON u.StudentId = ub.StudentId "
            "WHERE ub.BookId = ? AND (ub.BorrowState = 1 OR ub.BookingState > 0) "
            "ORDER BY ub.BookingState, ub.BorrowTime",
            (book["BookId"],),
        )
        loans, reservations = [], []
        for row in rows:
            if int(row["BorrowState"]) == 1:
                row["DueDate"] = due_date_str(row["BorrowTime"])
                row["Overdue"] = "YES" if is_overdue(row["BorrowTime"]) else "no"
                loans.append(row)
            if int(row["BookingState"]) > 0:
                row["QueuePosition"] = row["BookingState"]
                reservations.append(row)
        return {"book": book, "loans": loans, "reservations": reservations}


book_service = BookService()
