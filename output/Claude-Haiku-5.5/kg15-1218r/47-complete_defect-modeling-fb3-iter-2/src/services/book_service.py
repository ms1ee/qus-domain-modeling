"""Book service: CRUD, multi-condition search, inventory maintenance and book status."""
import sqlite3

from utils.database import TransactionAborted, count_of, db_manager, fetch_one
from utils.logger import log_error, log_operation
from utils.validators import validator

SEARCH_FIELDS = {
    "title": ("BookName", True),       # fuzzy
    "author": ("Auth", False),         # exact
    "category": ("Category", False),   # exact (filter)
    "book_id": ("BookId", False),      # exact
    "publisher": ("Publisher", False), # exact
}


def _clean_optional(value):
    if value is None:
        return None
    text = str(value).strip()
    return text if text else None


def _escape_like(text):
    return text.replace("\\", "\\\\").replace("%", "\\%").replace("_", "\\_")


class BookService:
    """Book CRUD and inventory logic. Permission checks are done by the menus."""

    def get_book_by_id(self, book_id):
        bid = "" if book_id is None else str(book_id).strip()
        if not bid:
            return None
        rows = db_manager.execute_query("SELECT * FROM book WHERE BookId = ?", (bid,))
        return rows[0] if rows else None

    def get_all_books(self):
        return db_manager.execute_query("SELECT * FROM book ORDER BY BookName, BookId")

    def search_books(self, field, keyword):
        """field is one of: title (fuzzy), author, category, book_id, publisher (exact)."""
        if field not in SEARCH_FIELDS:
            return []
        text = "" if keyword is None else str(keyword).strip()
        if not text:
            return []
        column, fuzzy = SEARCH_FIELDS[field]
        if fuzzy:
            sql = f"SELECT * FROM book WHERE {column} LIKE ? ESCAPE '\\' ORDER BY BookName"
            params = (f"%{_escape_like(text)}%",)
        else:
            sql = f"SELECT * FROM book WHERE {column} = ? ORDER BY BookName"
            params = (text,)
        return db_manager.execute_query(sql, params)

    def add_book(self, book_name, book_id, auth, category=None, publisher=None, publish_time=None, num_storage=0):
        checks = [
            validator.validate_book_name(book_name),
            validator.validate_book_id(book_id),
            validator.validate_author(auth),
            validator.validate_category(category),
            validator.validate_publisher(publisher),
        ]
        category_c = _clean_optional(category)
        publisher_c = _clean_optional(publisher)
        publish_c = _clean_optional(publish_time)
        if publish_c is not None:
            checks.append(validator.validate_date(publish_c))
        if num_storage is None or str(num_storage).strip() == "":
            num_storage = 0
        checks.append(validator.validate_non_negative_int(num_storage))
        for ok, msg in checks:
            if not ok:
                return False, msg

        bid = str(book_id).strip()
        name = str(book_name).strip()
        stock = int(str(num_storage).strip())
        if self.get_book_by_id(bid) is not None:
            return False, f"Book ID '{bid}' already exists."

        rows = db_manager.execute_update(
            "INSERT INTO book (BookName, BookId, Auth, Category, Publisher, PublishTime, "
            "NumStorage, NumCanBorrow, NumBookinged) VALUES (?, ?, ?, ?, ?, ?, ?, ?, 0)",
            (name, bid, str(auth).strip(), category_c, publisher_c, publish_c, stock, stock),
        )
        if rows <= 0:
            return False, "Failed to add the book because of a database error."
        log_operation("ADD_BOOK", "admin", f"book={bid} stock={stock}")
        return True, f"Book '{name}' (ID: {bid}) added successfully with {stock} copies."

    def update_book(self, book_id, book_name=None, auth=None, category=None, publisher=None,
                    publish_time=None, num_storage=None):
        """Update fields. None means unchanged; an empty optional field clears it."""
        bid = "" if book_id is None else str(book_id).strip()
        checks = []
        if book_name is not None:
            checks.append(validator.validate_book_name(book_name))
        if auth is not None:
            checks.append(validator.validate_author(auth))
        if category is not None:
            checks.append(validator.validate_category(category))
        if publisher is not None:
            checks.append(validator.validate_publisher(publisher))
        if publish_time is not None and _clean_optional(publish_time) is not None:
            checks.append(validator.validate_date(publish_time))
        if num_storage is not None:
            checks.append(validator.validate_non_negative_int(num_storage))
        for ok, msg in checks:
            if not ok:
                return False, msg

        try:
            with db_manager.transaction() as conn:
                book = fetch_one(conn, "SELECT * FROM book WHERE BookId = ?", (bid,))
                if book is None:
                    raise TransactionAborted("Book not found.")

                sets, params = [], []
                if book_name is not None:
                    sets.append("BookName = ?")
                    params.append(str(book_name).strip())
                if auth is not None:
                    sets.append("Auth = ?")
                    params.append(str(auth).strip())
                if category is not None:
                    sets.append("Category = ?")
                    params.append(_clean_optional(category))
                if publisher is not None:
                    sets.append("Publisher = ?")
                    params.append(_clean_optional(publisher))
                if publish_time is not None:
                    sets.append("PublishTime = ?")
                    params.append(_clean_optional(publish_time))
                if num_storage is not None:
                    new_total = int(str(num_storage).strip())
                    delta = new_total - book["NumStorage"]
                    new_available = book["NumCanBorrow"] + delta
                    on_loan = book["NumStorage"] - book["NumCanBorrow"]
                    if new_available < 0:
                        raise TransactionAborted(
                            f"Cannot set stock to {new_total}: {on_loan} copies are currently on loan."
                        )
                    if book["NumBookinged"] > new_total:
                        raise TransactionAborted(
                            f"Cannot set stock to {new_total}: {book['NumBookinged']} reservations exist."
                        )
                    sets += ["NumStorage = ?", "NumCanBorrow = ?"]
                    params += [new_total, new_available]

                if not sets:
                    raise TransactionAborted("No changes were specified.")
                sets.append("UpdateTime = CURRENT_TIMESTAMP")
                params.append(bid)
                conn.execute(f"UPDATE book SET {', '.join(sets)} WHERE BookId = ?", params)
        except TransactionAborted as exc:
            return False, str(exc)
        except (sqlite3.Error, OSError) as exc:
            log_error("UPDATE_BOOK", f"{bid}: {exc}")
            return False, "A database error occurred. The book was not updated."

        updated = self.get_book_by_id(bid)
        log_operation("UPDATE_BOOK", "admin", f"book={bid} updated")
        return True, f"Book '{updated['BookName']}' updated successfully."

    def delete_book(self, book_id):
        """Delete a book. Refused while copies are on loan or reservations exist."""
        bid = "" if book_id is None else str(book_id).strip()
        try:
            with db_manager.transaction() as conn:
                book = fetch_one(conn, "SELECT BookName FROM book WHERE BookId = ?", (bid,))
                if book is None:
                    raise TransactionAborted("Book not found.")
                on_loan = fetch_one(
                    conn, "SELECT COUNT(*) AS c FROM user_book WHERE BookId = ? AND BorrowState = 1", (bid,)
                )["c"]
                if on_loan:
                    raise TransactionAborted(f"Cannot delete: {on_loan} copies are currently on loan.")
                reserved = fetch_one(
                    conn, "SELECT COUNT(*) AS c FROM user_book WHERE BookId = ? AND BookingState > 0", (bid,)
                )["c"]
                if reserved:
                    raise TransactionAborted(f"Cannot delete: {reserved} reservation(s) are pending.")
                conn.execute("DELETE FROM user_book WHERE BookId = ?", (bid,))
                conn.execute("DELETE FROM book WHERE BookId = ?", (bid,))
                title = book["BookName"]
        except TransactionAborted as exc:
            return False, str(exc)
        except (sqlite3.Error, OSError) as exc:
            log_error("DELETE_BOOK", f"{bid}: {exc}")
            return False, "A database error occurred. The book was not deleted."
        log_operation("DELETE_BOOK", "admin", f"book={bid} deleted")
        return True, f"Book '{title}' (ID: {bid}) has been deleted."

    def get_book_status(self, book_id):
        """Return book details plus current loans, reservations and circulation counts."""
        book = self.get_book_by_id(book_id)
        if book is None:
            return None
        bid = book["BookId"]
        loans = db_manager.execute_query(
            "SELECT ub.StudentId, u.Name AS UserName, ub.BorrowTime FROM user_book ub "
            "LEFT JOIN user u ON u.StudentId = ub.StudentId "
            "WHERE ub.BookId = ? AND ub.BorrowState = 1 ORDER BY ub.BorrowTime",
            (bid,),
        )
        reservations = db_manager.execute_query(
            "SELECT ub.StudentId, u.Name AS UserName, ub.BookingState AS QueueNumber FROM user_book ub "
            "LEFT JOIN user u ON u.StudentId = ub.StudentId "
            "WHERE ub.BookId = ? AND ub.BorrowState = 0 AND ub.BookingState > 0 ORDER BY ub.BookingState",
            (bid,),
        )
        total_circulations = count_of(
            "SELECT COUNT(*) AS c FROM user_book WHERE BookId = ? AND BookingState = 0", (bid,)
        )
        return {
            "book": book,
            "active_loans": loans,
            "reservations": reservations,
            "total_circulations": total_circulations,
        }


book_service = BookService()
