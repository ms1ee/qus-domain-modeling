"""Book catalogue management: CRUD operations, multi-condition search and status queries."""
from services.common import (clean_value, count_active_loans, count_reservations, current_actor,
                             fetch_one, has_value, refresh_inventory)
from utils.database import DB_ERRORS, db_manager
from utils.logger import log_error, log_operation
from utils.validators import validator


class BookService:
    """Operations on the book table, including inventory maintenance."""

    def add_book(self, book_name, book_id, auth, category=None, publisher=None,
                 publish_time=None, num_storage=0):
        """Add a book. Returns (bool success, str message)."""
        checks = [
            validator.validate_book_name(book_name),
            validator.validate_book_id(book_id),
            validator.validate_author(auth),
        ]
        if has_value(category):
            checks.append(validator.validate_category(category))
        if has_value(publisher):
            checks.append(validator.validate_publisher(publisher))
        if has_value(publish_time):
            checks.append(validator.validate_date(publish_time))
        stock_text = "0" if not has_value(num_storage) else str(num_storage).strip()
        checks.append(validator.validate_stock(stock_text))
        for ok, message in checks:
            if not ok:
                return False, message
        bid = str(book_id).strip()
        name = str(book_name).strip()
        stock = int(stock_text)
        try:
            with db_manager.transaction() as conn:
                if fetch_one(conn, "SELECT BookId FROM book WHERE BookId = ?", (bid,)) is not None:
                    return False, f"Book ID {bid} already exists."
                conn.execute(
                    "INSERT INTO book (BookName, BookId, Auth, Category, Publisher, PublishTime, "
                    "NumStorage, NumCanBorrow, NumBookinged) VALUES (?, ?, ?, ?, ?, ?, ?, ?, 0)",
                    (name, bid, str(auth).strip(), clean_value(category), clean_value(publisher),
                     clean_value(publish_time), stock, stock))
        except DB_ERRORS as exc:
            log_error("ADD_BOOK", f"{exc}")
            return False, "Adding the book failed due to a database error."
        log_operation("ADD_BOOK", current_actor(), f"book={bid} title={name} stock={stock}")
        return True, f"Book '{name}' (ID: {bid}) added successfully with {stock} copies."

    def get_book_by_id(self, book_id):
        """Return the book record or None."""
        if not has_value(book_id):
            return None
        rows = db_manager.execute_query("SELECT * FROM book WHERE BookId = ?", (str(book_id).strip(),))
        return rows[0] if rows else None

    def get_all_books(self):
        return db_manager.execute_query("SELECT * FROM book ORDER BY BookId")

    def update_book(self, book_id, book_name=None, auth=None, category=None, publisher=None,
                    publish_time=None, num_storage=None):
        """Update book fields. None keeps a value; an empty string clears an optional field."""
        bid = str(book_id or "").strip()
        updates = {}
        if book_name is not None:
            ok, message = validator.validate_book_name(book_name)
            if not ok:
                return False, message
            updates["BookName"] = str(book_name).strip()
        if auth is not None:
            ok, message = validator.validate_author(auth)
            if not ok:
                return False, message
            updates["Auth"] = str(auth).strip()
        if category is not None:
            if category == "":
                updates["Category"] = None
            else:
                ok, message = validator.validate_category(category)
                if not ok:
                    return False, message
                updates["Category"] = str(category).strip()
        if publisher is not None:
            if publisher == "":
                updates["Publisher"] = None
            else:
                ok, message = validator.validate_publisher(publisher)
                if not ok:
                    return False, message
                updates["Publisher"] = str(publisher).strip()
        if publish_time is not None:
            if publish_time == "":
                updates["PublishTime"] = None
            else:
                ok, message = validator.validate_date(publish_time)
                if not ok:
                    return False, message
                updates["PublishTime"] = str(publish_time).strip()
        if num_storage is not None:
            ok, message = validator.validate_stock(num_storage)
            if not ok:
                return False, message
            updates["NumStorage"] = int(str(num_storage).strip())
        if not updates:
            return False, "No changes were provided."
        try:
            with db_manager.transaction() as conn:
                if fetch_one(conn, "SELECT BookId FROM book WHERE BookId = ?", (bid,)) is None:
                    return False, "Book not found."
                if "NumStorage" in updates:
                    new_storage = updates["NumStorage"]
                    loans = count_active_loans(conn, bid)
                    queued = count_reservations(conn, bid)
                    if new_storage < loans:
                        return False, f"Stock cannot be lower than the {loans} copies currently on loan."
                    if new_storage < queued:
                        return False, f"Stock cannot be lower than the {queued} pending reservation(s)."
                assignments = [f"{column} = ?" for column in updates]
                params = list(updates.values())
                conn.execute("UPDATE book SET " + ", ".join(assignments)
                             + ", UpdateTime = CURRENT_TIMESTAMP WHERE BookId = ?", params + [bid])
                refresh_inventory(conn, bid)
        except DB_ERRORS as exc:
            log_error("UPDATE_BOOK", f"{exc}")
            return False, "Update failed due to a database error."
        log_operation("UPDATE_BOOK", current_actor(), f"book={bid} fields={','.join(updates)}")
        return True, f"Book {bid} updated successfully."

    def delete_book(self, book_id):
        """Delete a book that has no circulation records. Returns (bool, message)."""
        bid = str(book_id or "").strip()
        try:
            with db_manager.transaction() as conn:
                if fetch_one(conn, "SELECT BookId FROM book WHERE BookId = ?", (bid,)) is None:
                    return False, "Book not found."
                records = fetch_one(conn, "SELECT COUNT(*) AS c FROM user_book WHERE BookId = ?", (bid,))["c"]
                if records:
                    return False, (f"Book {bid} has {records} circulation record(s) and cannot be deleted.")
                conn.execute("DELETE FROM book WHERE BookId = ?", (bid,))
        except DB_ERRORS as exc:
            log_error("DELETE_BOOK", f"{exc}")
            return False, "Deletion failed due to a database error."
        log_operation("DELETE_BOOK", current_actor(), f"book={bid}")
        return True, f"Book {bid} deleted successfully."

    def search_books(self, title=None, author=None, category=None, book_id=None, publisher=None):
        """Multi-condition search (conditions are combined with AND).

        title: fuzzy partial match; the other filters are exact matches.
        """
        clauses, params = [], []
        if has_value(title):
            keyword = str(title).strip().replace("\\", "\\\\").replace("%", "\\%").replace("_", "\\_")
            clauses.append("BookName LIKE ? ESCAPE '\\'")
            params.append(f"%{keyword}%")
        if has_value(author):
            clauses.append("Auth = ?")
            params.append(str(author).strip())
        if has_value(category):
            clauses.append("Category = ?")
            params.append(str(category).strip())
        if has_value(book_id):
            clauses.append("BookId = ?")
            params.append(str(book_id).strip())
        if has_value(publisher):
            clauses.append("Publisher = ?")
            params.append(str(publisher).strip())
        sql = "SELECT * FROM book"
        if clauses:
            sql += " WHERE " + " AND ".join(clauses)
        sql += " ORDER BY BookId"
        return db_manager.execute_query(sql, params)

    def get_book_status(self, book_id):
        """Return book details with current loans, reservation queue and circulation count."""
        book = self.get_book_by_id(book_id)
        if book is None:
            return None
        bid = book["BookId"]
        loans = db_manager.execute_query(
            "SELECT ub.StudentId, u.Name, ub.BorrowTime FROM user_book ub "
            "JOIN user u ON u.StudentId = ub.StudentId "
            "WHERE ub.BookId = ? AND ub.BorrowState = 1 ORDER BY ub.BorrowTime", (bid,))
        reservations = db_manager.execute_query(
            "SELECT ub.BookingState AS QueueNumber, ub.StudentId, u.Name FROM user_book ub "
            "JOIN user u ON u.StudentId = ub.StudentId "
            "WHERE ub.BookId = ? AND ub.BorrowState = 0 AND ub.BookingState > 0 "
            "ORDER BY ub.BookingState", (bid,))
        times = db_manager.execute_query(
            "SELECT COUNT(*) AS c FROM user_book WHERE BookId = ? "
            "AND (BorrowState = 1 OR ReturnTime IS NOT NULL)", (bid,))
        return {
            "book": book,
            "loans": loans,
            "reservations": reservations,
            "times_circulated": int(times[0]["c"]) if times else 0,
        }


book_service = BookService()
