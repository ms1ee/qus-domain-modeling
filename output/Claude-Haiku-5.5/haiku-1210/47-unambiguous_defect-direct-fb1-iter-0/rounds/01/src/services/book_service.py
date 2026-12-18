"""Book catalogue management: CRUD, search, inventory and status."""

from utils.database import DatabaseError, db_manager
from utils.logger import log_operation
from utils.validators import validator

BOOK_FIELD_COLUMNS = {
    "book_name": "BookName",
    "auth": "Auth",
    "category": "Category",
    "publisher": "Publisher",
    "publish_time": "PublishTime",
    "num_storage": "NumStorage",
}


class BookService:
    def get_book_by_id(self, book_id):
        bid = str(book_id or "").strip()
        if not bid:
            return None
        rows = db_manager.execute_query("SELECT * FROM book WHERE BookId = ?", (bid,))
        return rows[0] if rows else None

    def get_all_books(self):
        return db_manager.execute_query("SELECT * FROM book ORDER BY BookName, BookId")

    def count_books(self):
        rows = db_manager.execute_query("SELECT COUNT(*) AS c FROM book")
        return int(rows[0]["c"])

    @staticmethod
    def _escape_like(text):
        return text.replace("\\", "\\\\").replace("%", "\\%").replace("_", "\\_")

    def search_books(self, title=None, author=None, category=None, book_id=None, publisher=None):
        """Multi-condition search. Title is a partial match; other fields are exact matches."""
        conditions = []
        params = []
        if title and str(title).strip():
            conditions.append("BookName LIKE ? ESCAPE '\\'")
            params.append(f"%{self._escape_like(str(title).strip())}%")
        if author and str(author).strip():
            conditions.append("Auth = ?")
            params.append(str(author).strip())
        if category and str(category).strip():
            conditions.append("Category = ?")
            params.append(str(category).strip())
        if book_id and str(book_id).strip():
            conditions.append("BookId = ?")
            params.append(str(book_id).strip())
        if publisher and str(publisher).strip():
            conditions.append("Publisher = ?")
            params.append(str(publisher).strip())
        sql = "SELECT * FROM book"
        if conditions:
            sql += " WHERE " + " AND ".join(conditions)
        sql += " ORDER BY BookName, BookId"
        return db_manager.execute_query(sql, params)

    def add_book(self, book_name, book_id, auth, category=None, publisher=None,
                 publish_time=None, num_storage=0):
        name = str(book_name or "").strip()
        bid = str(book_id or "").strip()
        author = str(auth or "").strip()
        cat = "" if category is None else str(category).strip()
        pub = "" if publisher is None else str(publisher).strip()
        pub_time = "" if publish_time is None else str(publish_time).strip()
        stock_text = "0" if num_storage is None else str(num_storage).strip()
        checks = (
            validator.validate_book_title(name),
            validator.validate_book_id(bid),
            validator.validate_author(author),
            validator.validate_category(cat),
            validator.validate_publisher(pub),
            validator.validate_optional_date(pub_time),
            validator.validate_stock(stock_text),
        )
        for ok, msg in checks:
            if not ok:
                return False, msg
        stock = int(stock_text)
        result = None
        try:
            with db_manager.transaction() as conn:
                exists = db_manager.tx_query(conn, "SELECT BookId FROM book WHERE BookId = ?", (bid,))
                if exists:
                    result = (False, f"Book ID '{bid}' already exists. Use update to change it, "
                                     "or import to merge stock.")
                else:
                    db_manager.tx_update(
                        conn,
                        "INSERT INTO book (BookName, BookId, Auth, Category, Publisher, PublishTime, "
                        "NumStorage, NumCanBorrow, NumBookinged) VALUES (?, ?, ?, ?, ?, ?, ?, ?, 0)",
                        (name, bid, author, cat or None, pub or None, pub_time or None, stock, stock),
                    )
                    result = (True, f"Book '{name}' added successfully (ID: {bid}, stock: {stock}).")
        except DatabaseError:
            return False, "Adding the book failed because of a database error."
        if result[0]:
            log_operation("ADD_BOOK", None, f"book_id={bid} stock={stock}")
        return result

    def update_book(self, book_id, **fields):
        """Update book fields. Keys: book_name, auth, category, publisher, publish_time, num_storage."""
        bid = str(book_id or "").strip()
        ok, msg = validator.validate_book_id(bid)
        if not ok:
            return False, msg
        unknown = [key for key in fields if key not in BOOK_FIELD_COLUMNS]
        if unknown:
            return False, f"Unknown book field(s): {', '.join(unknown)}."
        field_validators = {
            "book_name": validator.validate_book_title,
            "auth": validator.validate_author,
            "category": validator.validate_category,
            "publisher": validator.validate_publisher,
            "publish_time": validator.validate_optional_date,
            "num_storage": validator.validate_stock,
        }
        updates = {}
        for key, value in fields.items():
            text = "" if value is None else str(value).strip()
            ok, msg = field_validators[key](text)
            if not ok:
                return False, msg
            column = BOOK_FIELD_COLUMNS[key]
            if key == "num_storage":
                updates[column] = int(text)
            else:
                updates[column] = text or None
        if not updates:
            return False, "No changes were specified."
        result = None
        try:
            with db_manager.transaction() as conn:
                rows = db_manager.tx_query(conn, "SELECT * FROM book WHERE BookId = ?", (bid,))
                if not rows:
                    result = (False, "Book not found.")
                else:
                    book = rows[0]
                    if "NumStorage" in updates:
                        new_storage = updates["NumStorage"]
                        on_loan = int(book["NumStorage"]) - int(book["NumCanBorrow"])
                        if new_storage - on_loan < 0:
                            result = (False, f"Stock cannot be lower than the {on_loan} copies "
                                             "currently on loan.")
                        elif new_storage < int(book["NumBookinged"]):
                            result = (False, f"Stock cannot be lower than the {book['NumBookinged']} "
                                             "reservations in the queue.")
                        else:
                            updates["NumCanBorrow"] = new_storage - on_loan
                    if result is None:
                        assignments = ", ".join(f"{col} = ?" for col in updates)
                        db_manager.tx_update(conn, f"UPDATE book SET {assignments} WHERE BookId = ?",
                                             list(updates.values()) + [bid])
                        result = (True, f"Book information updated successfully (ID: {bid}).")
        except DatabaseError:
            return False, "Update failed because of a database error."
        if result[0]:
            log_operation("UPDATE_BOOK", None, f"book_id={bid} fields={','.join(updates)}")
        return result

    def merge_stock(self, book_id, quantity):
        """Add `quantity` copies to an existing book (used by import merging)."""
        bid = str(book_id or "").strip()
        ok, msg = validator.validate_stock(quantity)
        if not ok:
            return False, msg
        qty = int(str(quantity).strip())
        result = None
        try:
            with db_manager.transaction() as conn:
                rows = db_manager.tx_query(conn, "SELECT BookId FROM book WHERE BookId = ?", (bid,))
                if not rows:
                    result = (False, "Book not found.")
                else:
                    db_manager.tx_update(
                        conn,
                        "UPDATE book SET NumStorage = NumStorage + ?, NumCanBorrow = NumCanBorrow + ? "
                        "WHERE BookId = ?",
                        (qty, qty, bid),
                    )
                    result = (True, f"Merged {qty} copies into book {bid}.")
        except DatabaseError:
            return False, "Stock merge failed because of a database error."
        return result

    def delete_book(self, book_id):
        bid = str(book_id or "").strip()
        result = None
        try:
            with db_manager.transaction() as conn:
                rows = db_manager.tx_query(conn, "SELECT BookName FROM book WHERE BookId = ?", (bid,))
                if not rows:
                    result = (False, "Book not found.")
                else:
                    active = db_manager.tx_query(
                        conn,
                        "SELECT COUNT(*) AS c FROM user_book WHERE BookId = ? "
                        "AND (BorrowState = 1 OR BookingState > 0)",
                        (bid,),
                    )
                    count = int(active[0]["c"])
                    if count > 0:
                        result = (False, f"Cannot delete: {count} active loan(s) or reservation(s) "
                                         "exist for this book.")
                    else:
                        db_manager.tx_update(conn, "DELETE FROM user_book WHERE BookId = ?", (bid,))
                        db_manager.tx_update(conn, "DELETE FROM book WHERE BookId = ?", (bid,))
                        result = (True, f"Book '{rows[0]['BookName']}' (ID: {bid}) deleted.")
        except DatabaseError:
            return False, "Deletion failed because of a database error."
        if result[0]:
            log_operation("DELETE_BOOK", None, f"book_id={bid}")
        return result

    def get_book_status(self, book_id):
        """Return book details with circulation status, or None if the book does not exist."""
        book = self.get_book_by_id(book_id)
        if book is None:
            return None
        bid = book["BookId"]
        loans = db_manager.execute_query(
            "SELECT ub.StudentId, u.Name, ub.BorrowTime FROM user_book ub "
            "JOIN user u ON u.StudentId = ub.StudentId "
            "WHERE ub.BookId = ? AND ub.BorrowState = 1 ORDER BY ub.BorrowTime",
            (bid,),
        )
        reservations = db_manager.execute_query(
            "SELECT ub.BookingState AS QueueNo, ub.StudentId, u.Name FROM user_book ub "
            "JOIN user u ON u.StudentId = ub.StudentId "
            "WHERE ub.BookId = ? AND ub.BookingState > 0 ORDER BY ub.BookingState",
            (bid,),
        )
        times = db_manager.execute_query(
            "SELECT (SELECT COUNT(*) FROM borrow_history WHERE BookId = ?) + "
            "(SELECT COUNT(*) FROM user_book WHERE BookId = ? AND BorrowState = 1) AS c",
            (bid, bid),
        )
        return {
            "book": book,
            "active_loans": loans,
            "reservations": reservations,
            "times_borrowed": int(times[0]["c"]),
        }


book_service = BookService()
