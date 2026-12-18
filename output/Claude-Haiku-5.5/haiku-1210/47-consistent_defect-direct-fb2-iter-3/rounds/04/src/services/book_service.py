"""Book catalogue service: CRUD, multi-condition search and inventory maintenance."""
from services.auth_service import auth_service
from services.borrow_service import process_reservation_queue
from utils.database import DB_ERRORS, db_manager
from utils.logger import log_error, log_operation
from utils.validators import validator


def _text(value):
    return "" if value is None else str(value).strip()


def _optional(value):
    text = _text(value)
    return text or None


def _escape_like(text):
    return text.replace("!", "!!").replace("%", "!%").replace("_", "!_")


def _operator():
    return auth_service.current_student_id() or "system"


class BookService:
    """Book CRUD and search. Inventory: NumStorage = total copies, NumCanBorrow = available copies,
    NumBookinged = reservation queue length."""

    def get_book_by_id(self, book_id):
        bid = _text(book_id)
        if not bid:
            return None
        rows = db_manager.execute_query("SELECT * FROM book WHERE BookId = ?", (bid,))
        return rows[0] if rows else None

    def get_all_books(self):
        return db_manager.execute_query("SELECT * FROM book ORDER BY BookName, BookId")

    def count_books(self):
        rows = db_manager.execute_query("SELECT COUNT(*) AS total FROM book")
        return rows[0]["total"] if rows else 0

    def add_book(self, book_name, book_id, auth, category=None, publisher=None, publish_time=None, num_storage=0):
        name = _text(book_name)
        bid = _text(book_id)
        author = _text(auth)
        cat = _optional(category)
        pub = _optional(publisher)
        pt = _optional(publish_time)
        stock_text = _text(num_storage) or "0"

        ok, error = validator.validate_book_name(name)
        if not ok:
            return False, error
        ok, error = validator.validate_book_id(bid)
        if not ok:
            return False, error
        ok, error = validator.validate_author(author)
        if not ok:
            return False, error
        if cat is not None:
            ok, error = validator.validate_category(cat)
            if not ok:
                return False, error
        if pub is not None:
            ok, error = validator.validate_publisher(pub)
            if not ok:
                return False, error
        if pt is not None:
            ok, error = validator.validate_date(pt)
            if not ok:
                return False, error
        ok, error = validator.validate_non_negative_int(stock_text)
        if not ok:
            return False, error
        stock = int(stock_text)

        if self.get_book_by_id(bid) is not None:
            return False, f"A book with ID {bid} already exists. Use the update function to change it."
        try:
            db_manager.execute_update(
                "INSERT INTO book (BookName, BookId, Auth, Category, Publisher, PublishTime, "
                "NumStorage, NumCanBorrow, NumBookinged) VALUES (?, ?, ?, ?, ?, ?, ?, ?, 0)",
                (name, bid, author, cat, pub, pt, stock, stock),
            )
        except DB_ERRORS as exc:
            log_error("add_book", str(exc))
            return False, "Adding the book failed due to a database error."
        log_operation("add_book", _operator(), f"added book {bid} '{name}' with {stock} copies")
        return True, f"Book '{name}' ({bid}) added successfully with {stock} copies."

    def update_book(self, book_id, book_name=None, auth=None, category=None, publisher=None,
                    publish_time=None, num_storage=None):
        """Update book fields. None means unchanged; an empty string clears optional fields."""
        bid = _text(book_id)
        updates = {}
        if book_name is not None:
            ok, error = validator.validate_book_name(book_name)
            if not ok:
                return False, error
            updates["BookName"] = _text(book_name)
        if auth is not None:
            ok, error = validator.validate_author(auth)
            if not ok:
                return False, error
            updates["Auth"] = _text(auth)
        if category is not None:
            text = _text(category)
            if text:
                ok, error = validator.validate_category(text)
                if not ok:
                    return False, error
            updates["Category"] = text or None
        if publisher is not None:
            text = _text(publisher)
            if text:
                ok, error = validator.validate_publisher(text)
                if not ok:
                    return False, error
            updates["Publisher"] = text or None
        if publish_time is not None:
            text = _text(publish_time)
            if text:
                ok, error = validator.validate_date(text)
                if not ok:
                    return False, error
            updates["PublishTime"] = text or None
        stock_value = None
        if num_storage is not None:
            text = _text(num_storage)
            ok, error = validator.validate_non_negative_int(text)
            if not ok:
                return False, error
            stock_value = int(text)
        if not updates and stock_value is None:
            return False, "No changes were specified."

        try:
            with db_manager.transaction() as conn:
                row = conn.execute("SELECT * FROM book WHERE BookId = ?", (bid,)).fetchone()
                if row is None:
                    return False, "Book not found."
                if stock_value is not None:
                    old_total = row["NumStorage"]
                    borrowed = old_total - row["NumCanBorrow"]
                    if stock_value < borrowed:
                        return False, f"Stock cannot be less than the {borrowed} copy(ies) currently on loan."
                    if stock_value < row["NumBookinged"]:
                        return False, (f"Stock cannot be less than the {row['NumBookinged']} "
                                       "pending reservation(s).")
                    updates["NumStorage"] = stock_value
                    updates["NumCanBorrow"] = stock_value - borrowed
                if updates:
                    assignments = ", ".join(f"{column} = ?" for column in updates)
                    params = list(updates.values()) + [bid]
                    conn.execute(
                        f"UPDATE book SET {assignments}, UpdateTime = CURRENT_TIMESTAMP WHERE BookId = ?",
                        params,
                    )
                notices = process_reservation_queue(conn, bid)
        except DB_ERRORS as exc:
            log_error("update_book", str(exc))
            return False, "Update failed due to a database error."
        log_operation("update_book", _operator(), f"updated book {bid}: {', '.join(updates.keys())}")
        message = "Book information updated successfully."
        for notice in notices:
            message += f"\n  {notice}"
        return True, message

    def delete_book(self, book_id):
        """Delete a book. Only books without any circulation records can be deleted."""
        bid = _text(book_id)
        if not bid:
            return False, "Book ID cannot be empty."
        book = self.get_book_by_id(bid)
        if book is None:
            return False, "Book not found."
        records = db_manager.execute_query("SELECT COUNT(*) AS total FROM user_book WHERE BookId = ?", (bid,))
        if not records:
            return False, "Could not verify circulation records. Deletion cancelled."
        if records[0]["total"] > 0:
            return False, "This book has circulation records and cannot be deleted."
        try:
            db_manager.execute_update("DELETE FROM book WHERE BookId = ?", (bid,))
        except DB_ERRORS as exc:
            log_error("delete_book", str(exc))
            return False, "Deletion failed due to a database error."
        log_operation("delete_book", _operator(), f"deleted book {bid}")
        return True, f"Book '{book['BookName']}' ({bid}) has been deleted."

    def search_books(self, title=None, author=None, category=None, book_id=None, publisher=None):
        """Multi-condition search. Title is a partial match; other fields are exact matches."""
        conditions, params = [], []
        text = _optional(title)
        if text:
            conditions.append("BookName LIKE ? ESCAPE '!'")
            params.append(f"%{_escape_like(text)}%")
        text = _optional(author)
        if text:
            conditions.append("Auth = ?")
            params.append(text)
        text = _optional(category)
        if text:
            conditions.append("Category = ?")
            params.append(text)
        text = _optional(book_id)
        if text:
            conditions.append("BookId = ?")
            params.append(text)
        text = _optional(publisher)
        if text:
            conditions.append("Publisher = ?")
            params.append(text)
        sql = "SELECT * FROM book"
        if conditions:
            sql += " WHERE " + " AND ".join(conditions)
        sql += " ORDER BY BookName, BookId"
        return db_manager.execute_query(sql, params)


book_service = BookService()
