"""Book catalogue management with inventory tracking and multi-condition search."""
from services.borrow_service import fulfill_reservations
from utils.database import db_manager
from utils.logger import log_error, log_operation
from utils.validators import validator


def _optional(value):
    if value is None:
        return None
    text = str(value).strip()
    return text or None


def _like_pattern(keyword):
    escaped = keyword.replace("\\", "\\\\").replace("%", "\\%").replace("_", "\\_")
    return f"%{escaped}%"


class BookService:
    """Business logic for the book table."""

    def add_book(self, book_name, book_id, auth, category=None, publisher=None,
                 publish_time=None, num_storage=0):
        checks = [
            validator.validate_book_title(book_name),
            validator.validate_book_id(book_id),
            validator.validate_author(auth),
            validator.validate_category(category),
            validator.validate_publisher(publisher),
            validator.validate_publish_time(publish_time),
        ]
        for ok, msg in checks:
            if not ok:
                return False, msg

        stock_text = "0" if num_storage is None or str(num_storage).strip() == "" else str(num_storage).strip()
        ok, msg = validator.validate_stock(stock_text)
        if not ok:
            return False, msg
        stock = int(stock_text)

        bid = str(book_id).strip()
        title = str(book_name).strip()
        try:
            if self.get_book_by_id(bid) is not None:
                return False, f"Book ID {bid} already exists."
            saved = db_manager.execute_update(
                "INSERT INTO book (BookName, BookId, Auth, Category, Publisher, PublishTime, "
                "NumStorage, NumCanBorrow, NumBookinged) VALUES (?, ?, ?, ?, ?, ?, ?, ?, 0)",
                (title, bid, str(auth).strip(), _optional(category), _optional(publisher),
                 _optional(publish_time), stock, stock),
            )
            if not saved:
                return False, "Could not save the book. Please try again."
            log_operation("book_add", "admin", f"{bid} stock={stock}")
            return True, f"Book '{title}' ({bid}) added successfully with {stock} copies."
        except Exception as exc:
            log_error("book_add", str(exc))
            return False, "Adding the book failed due to a system error."

    def get_book_by_id(self, book_id):
        if book_id is None:
            return None
        bid = str(book_id).strip()
        if not bid:
            return None
        rows = db_manager.execute_query("SELECT * FROM book WHERE BookId = ?", (bid,))
        return rows[0] if rows else None

    def get_all_books(self):
        return db_manager.execute_query("SELECT * FROM book ORDER BY BookName, BookId")

    def search_books(self, title=None, author=None, category=None, book_id=None, publisher=None):
        """Multi-condition search. Title is a fuzzy match; other fields are exact."""
        clauses, params = [], []
        if _optional(title):
            clauses.append("BookName LIKE ? ESCAPE '\\'")
            params.append(_like_pattern(_optional(title)))
        exact = (("Auth", author), ("Category", category), ("Publisher", publisher), ("BookId", book_id))
        for column, value in exact:
            if _optional(value):
                clauses.append(f"{column} = ?")
                params.append(_optional(value))
        sql = "SELECT * FROM book"
        if clauses:
            sql += " WHERE " + " AND ".join(clauses)
        sql += " ORDER BY BookName, BookId"
        return db_manager.execute_query(sql, params)

    def update_book(self, book_id, book_name=None, auth=None, category=None, publisher=None,
                    publish_time=None, num_storage=None):
        """Update book fields. None keeps a field; an empty string clears an optional one."""
        ok, msg = validator.validate_book_id(book_id)
        if not ok:
            return False, msg
        bid = str(book_id).strip()

        if book_name is not None:
            ok, msg = validator.validate_book_title(book_name)
            if not ok:
                return False, msg
        if auth is not None:
            ok, msg = validator.validate_author(auth)
            if not ok:
                return False, msg
        if category is not None:
            ok, msg = validator.validate_category(category)
            if not ok:
                return False, msg
        if publisher is not None:
            ok, msg = validator.validate_publisher(publisher)
            if not ok:
                return False, msg
        if publish_time is not None:
            ok, msg = validator.validate_publish_time(publish_time)
            if not ok:
                return False, msg
        if num_storage is not None:
            ok, msg = validator.validate_stock(num_storage)
            if not ok:
                return False, msg

        try:
            with db_manager.transaction() as conn:
                row = conn.execute("SELECT * FROM book WHERE BookId = ?", (bid,)).fetchone()
                if row is None:
                    return False, "Book not found."

                new_name = row["BookName"] if book_name is None else book_name.strip()
                new_auth = row["Auth"] if auth is None else auth.strip()
                new_category = row["Category"] if category is None else _optional(category)
                new_publisher = row["Publisher"] if publisher is None else _optional(publisher)
                new_publish = row["PublishTime"] if publish_time is None else _optional(publish_time)
                new_storage = int(row["NumStorage"])
                new_can_borrow = int(row["NumCanBorrow"])

                if num_storage is not None:
                    new_storage = int(str(num_storage).strip())
                    on_loan = int(row["NumStorage"]) - int(row["NumCanBorrow"])
                    if new_storage < on_loan:
                        return False, (f"Stock cannot be lower than {on_loan}, "
                                       f"the number of copies currently on loan.")
                    if new_storage < int(row["NumBookinged"]):
                        return False, (f"Stock cannot be lower than the {row['NumBookinged']} "
                                       f"pending reservations.")
                    new_can_borrow = new_storage - on_loan

                conn.execute(
                    "UPDATE book SET BookName = ?, Auth = ?, Category = ?, Publisher = ?, "
                    "PublishTime = ?, NumStorage = ?, NumCanBorrow = ?, "
                    "UpdateTime = CURRENT_TIMESTAMP WHERE BookId = ?",
                    (new_name, new_auth, new_category, new_publisher, new_publish,
                     new_storage, new_can_borrow, bid),
                )
                notified = fulfill_reservations(conn, bid)

            log_operation("book_update", "admin", bid)
            message = f"Book '{new_name}' ({bid}) updated successfully."
            message += f" Stock: {new_storage} total, {new_can_borrow} available."
            for student in notified:
                message += f" Queue notice: a copy was assigned to student {student}."
            return True, message
        except Exception as exc:
            log_error("book_update", str(exc))
            return False, "Update failed due to a system error."

    def delete_book(self, book_id):
        """Delete a book. The menu must ask for confirmation before calling this."""
        ok, msg = validator.validate_book_id(book_id)
        if not ok:
            return False, msg
        bid = str(book_id).strip()
        book = self.get_book_by_id(bid)
        if book is None:
            return False, "Book not found."

        loans = db_manager.execute_query(
            "SELECT COUNT(*) AS c FROM user_book WHERE BookId = ? AND BorrowState = 1", (bid,)
        )
        on_loan = int(loans[0]["c"]) if loans else 0
        if on_loan > 0:
            return False, f"Cannot delete: {on_loan} copy(ies) are still on loan."
        pending = int(book["NumBookinged"] or 0)
        if db_manager.execute_update("DELETE FROM book WHERE BookId = ?", (bid,)):
            log_operation("book_delete", "admin", bid)
            note = f" {pending} pending reservation(s) were removed." if pending else ""
            return True, f"Book '{book['BookName']}' ({bid}) deleted.{note}"
        return False, "Deletion failed. Please try again."


book_service = BookService()
