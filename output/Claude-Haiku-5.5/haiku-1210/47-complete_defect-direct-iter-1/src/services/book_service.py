"""Book catalogue management: CRUD, search, stock maintenance and status."""
from config.settings import LOW_STOCK_THRESHOLD
from utils.dateutils import due_date_for, is_overdue
from utils.database import DatabaseError, db_manager
from utils.logger import current_actor, log_operation
from utils.validators import validator

DB_ERROR_MSG = "A database error occurred. Please try again later."


def _clean(value):
    if value is None:
        return None
    text = str(value).strip()
    return text or None


class BookService:
    """Book business logic. Permission checks are done by the menus."""

    UPDATABLE_FIELDS = {
        "book_name": "BookName",
        "auth": "Auth",
        "category": "Category",
        "publisher": "Publisher",
        "publish_time": "PublishTime",
        "num_storage": "NumStorage",
    }

    def add_book(self, book_name, book_id, auth, category=None, publisher=None,
                 publish_time=None, num_storage=0):
        """Add a book with all 7 attributes. Returns (success, message)."""
        ok, err = validator.validate_book_name(book_name)
        if not ok:
            return False, err
        ok, err = validator.validate_book_id(book_id)
        if not ok:
            return False, err
        ok, err = validator.validate_author(auth)
        if not ok:
            return False, err
        ok, err = validator.validate_category(category)
        if not ok:
            return False, err
        ok, err = validator.validate_publisher(publisher)
        if not ok:
            return False, err
        ok, err = validator.validate_optional_date(publish_time)
        if not ok:
            return False, err
        stock_text = "0" if num_storage in (None, "") else str(num_storage).strip()
        ok, err = validator.validate_stock(stock_text)
        if not ok:
            return False, err

        bid = str(book_id).strip()
        stock = int(stock_text)
        if self.get_book_by_id(bid) is not None:
            return False, f"Book ID {bid} already exists."
        try:
            db_manager.execute_update(
                "INSERT INTO book (BookName, BookId, Auth, Category, Publisher, PublishTime, "
                "NumStorage, NumCanBorrow, NumBookinged) VALUES (?, ?, ?, ?, ?, ?, ?, ?, 0)",
                (str(book_name).strip(), bid, str(auth).strip(), _clean(category),
                 _clean(publisher), _clean(publish_time), stock, stock),
            )
        except DatabaseError:
            return False, DB_ERROR_MSG
        log_operation("BOOK_ADD", current_actor(), f"added book {bid} '{str(book_name).strip()}' x{stock}")
        return True, f"Book '{str(book_name).strip()}' (ID {bid}) added with {stock} copies."

    def get_book_by_id(self, book_id):
        bid = _clean(book_id)
        if bid is None:
            return None
        try:
            rows = db_manager.execute_query("SELECT * FROM book WHERE BookId = ?", (bid,))
        except DatabaseError:
            return None
        return rows[0] if rows else None

    def search_books(self, title=None, author=None, category=None, book_id=None, publisher=None):
        """Multi-condition search. Title is fuzzy; the other fields match exactly."""
        conditions, params = [], []
        if _clean(title):
            conditions.append("BookName LIKE ?")
            params.append(f"%{_clean(title)}%")
        if _clean(author):
            conditions.append("Auth = ?")
            params.append(_clean(author))
        if _clean(category):
            conditions.append("Category = ?")
            params.append(_clean(category))
        if _clean(book_id):
            conditions.append("BookId = ?")
            params.append(_clean(book_id))
        if _clean(publisher):
            conditions.append("Publisher = ?")
            params.append(_clean(publisher))
        sql = "SELECT * FROM book"
        if conditions:
            sql += " WHERE " + " AND ".join(conditions)
        sql += " ORDER BY BookName, BookId"
        try:
            return db_manager.execute_query(sql, tuple(params))
        except DatabaseError:
            return []

    def get_all_books(self):
        return self.search_books()

    def get_low_stock_books(self, threshold=LOW_STOCK_THRESHOLD):
        try:
            return db_manager.execute_query(
                "SELECT BookName, BookId, NumStorage FROM book WHERE NumStorage < ? "
                "ORDER BY NumStorage, BookName",
                (threshold,),
            )
        except DatabaseError:
            return []

    def update_book(self, book_id, **fields):
        """Update book attributes. Keyword names: book_name, auth, category, publisher,
        publish_time, num_storage. Returns (success, message)."""
        book = self.get_book_by_id(book_id)
        if book is None:
            return False, "Book not found."
        bid = book["BookId"]
        updates = {}
        for key, value in fields.items():
            if key not in self.UPDATABLE_FIELDS:
                return False, f"Unknown field: {key}"
            if key == "book_name":
                ok, err = validator.validate_book_name(value)
                updates["BookName"] = str(value).strip()
            elif key == "auth":
                ok, err = validator.validate_author(value)
                updates["Auth"] = str(value).strip()
            elif key == "category":
                ok, err = validator.validate_category(value)
                updates["Category"] = _clean(value)
            elif key == "publisher":
                ok, err = validator.validate_publisher(value)
                updates["Publisher"] = _clean(value)
            elif key == "publish_time":
                ok, err = validator.validate_optional_date(value)
                updates["PublishTime"] = _clean(value)
            else:
                ok, err = validator.validate_stock(value)
                updates["NumStorage"] = int(str(value).strip())
            if not ok:
                return False, err
        if not updates:
            return False, "Nothing to update."
        try:
            with db_manager.transaction() as conn:
                row = db_manager.tx_query(conn, "SELECT * FROM book WHERE BookId = ?", (bid,))
                if not row:
                    return False, "Book not found."
                row = row[0]
                if "NumStorage" in updates:
                    new_stock = updates["NumStorage"]
                    loans = self._active_loans(conn, bid)
                    minimum = max(loans, int(row["NumBookinged"] or 0))
                    if new_stock < minimum:
                        return False, (f"Stock cannot be lower than {minimum} "
                                       f"(copies on loan or reservations).")
                    updates["NumCanBorrow"] = new_stock - loans
                assignments = [f"{column} = ?" for column in updates]
                params = list(updates.values())
                params.append(bid)
                db_manager.tx_update(
                    conn,
                    f"UPDATE book SET {', '.join(assignments)}, UpdateTime = CURRENT_TIMESTAMP "
                    f"WHERE BookId = ?",
                    tuple(params),
                )
        except DatabaseError:
            return False, DB_ERROR_MSG
        confirmed = self.get_book_by_id(bid)
        log_operation("BOOK_UPDATE", current_actor(), f"updated book {bid}")
        return True, f"Book {bid} updated successfully. Title now: '{confirmed['BookName']}'."

    @staticmethod
    def _active_loans(conn, bid):
        return db_manager.tx_query(
            conn, "SELECT COUNT(*) AS c FROM user_book WHERE BookId = ? AND BorrowState = 1", (bid,)
        )[0]["c"]

    def delete_book(self, book_id):
        """Delete a book. Blocked while copies are on loan. Returns (success, message)."""
        book = self.get_book_by_id(book_id)
        if book is None:
            return False, "Book not found."
        bid = book["BookId"]
        try:
            with db_manager.transaction() as conn:
                loans = self._active_loans(conn, bid)
                if loans:
                    return False, f"Cannot delete: {loans} copy/copies are currently on loan."
                db_manager.tx_update(conn, "DELETE FROM user_book WHERE BookId = ?", (bid,))
                db_manager.tx_update(conn, "DELETE FROM book WHERE BookId = ?", (bid,))
        except DatabaseError:
            return False, DB_ERROR_MSG
        log_operation("BOOK_DELETE", current_actor(), f"deleted book {bid}")
        return True, f"Book '{book['BookName']}' (ID {bid}) has been deleted."

    def get_book_status(self, book_id):
        """Return book details with current loans, ready pickups and the reservation queue."""
        book = self.get_book_by_id(book_id)
        if book is None:
            return None
        bid = book["BookId"]
        try:
            loans = db_manager.execute_query(
                "SELECT StudentId, BorrowTime FROM user_book WHERE BookId = ? AND BorrowState = 1 "
                "ORDER BY BorrowTime, id",
                (bid,),
            )
            for loan in loans:
                due = due_date_for(loan["BorrowTime"])
                loan["DueDate"] = due.isoformat() if due else "-"
                loan["Overdue"] = "YES" if is_overdue(loan["BorrowTime"]) else "no"
            reservations = db_manager.execute_query(
                "SELECT StudentId, BookingState AS QueueNumber, BorrowTime FROM user_book "
                "WHERE BookId = ? AND BookingState > 0 ORDER BY BookingState",
                (bid,),
            )
            ready = db_manager.execute_query(
                "SELECT StudentId FROM user_book WHERE BookId = ? AND BorrowState = 0 "
                "AND BookingState = 0 AND ReturnTime IS NULL",
                (bid,),
            )
        except DatabaseError:
            return None
        return {"book": book, "loans": loans, "reservations": reservations, "ready": ready}


book_service = BookService()
