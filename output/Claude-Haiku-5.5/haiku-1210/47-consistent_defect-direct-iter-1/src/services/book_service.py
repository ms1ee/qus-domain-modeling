"""Book catalogue service: CRUD, search and inventory maintenance."""

from utils.database import (
    BusinessRuleError,
    db_manager,
    perform_transaction,
    tx_exec,
    tx_one,
)
from utils.logger import get_current_operator, log_operation, log_system_event
from utils.validators import validator

FIELD_COLUMNS = {
    "book_name": "BookName",
    "auth": "Auth",
    "category": "Category",
    "publisher": "Publisher",
    "publish_time": "PublishTime",
    "num_storage": "NumStorage",
}
OPTIONAL_FIELDS = ("category", "publisher", "publish_time")
FIELD_VALIDATORS = {
    "book_name": validator.validate_book_name,
    "auth": validator.validate_author,
    "category": validator.validate_category,
    "publisher": validator.validate_publisher,
    "publish_time": validator.validate_optional_date,
    "num_storage": validator.validate_stock,
}


def _text(value):
    return "" if value is None else str(value).strip()


class BookService:
    def add_book(self, book_name, book_id, auth, category=None, publisher=None, publish_time=None, num_storage=0):
        name = _text(book_name)
        bid = _text(book_id)
        author = _text(auth)
        cat = _text(category)
        pub = _text(publisher)
        pt = _text(publish_time)
        stock_text = _text(num_storage) or "0"

        checks = [
            validator.validate_book_name(name),
            validator.validate_book_id(bid),
            validator.validate_author(author),
            validator.validate_category(cat),
            validator.validate_publisher(pub),
            validator.validate_optional_date(pt),
            validator.validate_stock(stock_text),
        ]
        for ok, message in checks:
            if not ok:
                return False, message
        stock = int(stock_text)

        def work(conn):
            if tx_one(conn, "SELECT BookId FROM book WHERE BookId = ?", (bid,)) is not None:
                raise BusinessRuleError("A book with this ID already exists.")
            tx_exec(
                conn,
                """INSERT INTO book (BookName, BookId, Auth, Category, Publisher, PublishTime,
                                     NumStorage, NumCanBorrow, NumBookinged)
                   VALUES (?, ?, ?, ?, ?, ?, ?, ?, 0)""",
                (name, bid, author, cat or None, pub or None, pt or None, stock, stock),
            )
            return True

        ok, result = perform_transaction(work)
        if not ok:
            return False, result
        log_operation("add_book", get_current_operator(), f"added book {bid} '{name}' with stock {stock}")
        return True, f"Book '{name}' (ID: {bid}) added with {stock} copies."

    def get_book_by_id(self, book_id):
        bid = _text(book_id)
        if not bid:
            return None
        rows = db_manager.execute_query("SELECT * FROM book WHERE BookId = ?", (bid,))
        return rows[0] if rows else None

    def get_all_books(self):
        return db_manager.execute_query("SELECT * FROM book ORDER BY BookId")

    def update_book(self, book_id, **changes):
        bid = _text(book_id)
        if not bid:
            return False, "Book ID cannot be empty."
        unknown = [key for key in changes if key not in FIELD_COLUMNS]
        if unknown:
            return False, f"Unknown field(s): {', '.join(unknown)}"

        cleaned = {}
        for key, raw in changes.items():
            if raw is None:
                continue
            value = _text(raw)
            if key in OPTIONAL_FIELDS and value == "":
                cleaned[key] = None
                continue
            ok, message = FIELD_VALIDATORS[key](value)
            if not ok:
                return False, message
            cleaned[key] = int(value) if key == "num_storage" else value
        if not cleaned:
            return False, "No changes were provided."

        def work(conn):
            book = tx_one(conn, "SELECT * FROM book WHERE BookId = ?", (bid,))
            if book is None:
                raise BusinessRuleError("Book not found.")
            assignments = []
            params = []
            for key, value in cleaned.items():
                if key == "num_storage":
                    on_loan = book["NumStorage"] - book["NumCanBorrow"]
                    if value < on_loan:
                        raise BusinessRuleError(f"Stock cannot be less than the {on_loan} copies currently on loan.")
                    if value < book["NumBookinged"]:
                        raise BusinessRuleError(
                            f"Stock cannot be less than the {book['NumBookinged']} pending reservations."
                        )
                    assignments.extend(["NumStorage = ?", "NumCanBorrow = ?"])
                    params.extend([value, value - on_loan])
                else:
                    assignments.append(f"{FIELD_COLUMNS[key]} = ?")
                    params.append(value)
            assignments.append("UpdateTime = CURRENT_TIMESTAMP")
            tx_exec(conn, f"UPDATE book SET {', '.join(assignments)} WHERE BookId = ?", params + [bid])
            return sorted(cleaned.keys())

        ok, result = perform_transaction(work)
        if not ok:
            return False, result
        log_operation("update_book", get_current_operator(), f"updated book {bid}: {', '.join(result)}")
        return True, f"Book {bid} updated successfully ({', '.join(result)})."

    def delete_book(self, book_id):
        bid = _text(book_id)

        def work(conn):
            if tx_one(conn, "SELECT BookId FROM book WHERE BookId = ?", (bid,)) is None:
                raise BusinessRuleError("Book not found.")
            records = tx_one(conn, "SELECT COUNT(*) AS c FROM user_book WHERE BookId = ?", (bid,))
            if records and records["c"]:
                raise BusinessRuleError("This book has circulation records and cannot be deleted.")
            tx_exec(conn, "DELETE FROM book WHERE BookId = ?", (bid,))
            return True

        ok, result = perform_transaction(work)
        if not ok:
            return False, result
        log_operation("delete_book", get_current_operator(), f"deleted book {bid}")
        return True, f"Book {bid} deleted."

    @staticmethod
    def _escape_like(text):
        return text.replace("\\", "\\\\").replace("%", "\\%").replace("_", "\\_")

    def search_books(self, title=None, author=None, category=None, book_id=None, publisher=None):
        """Multi-condition search. Title is a fuzzy match; other fields are exact matches."""
        conditions = []
        params = []
        if _text(title):
            conditions.append("BookName LIKE ? ESCAPE '\\'")
            params.append(f"%{self._escape_like(_text(title))}%")
        if _text(author):
            conditions.append("Auth = ?")
            params.append(_text(author))
        if _text(category):
            conditions.append("Category = ?")
            params.append(_text(category))
        if _text(book_id):
            conditions.append("BookId = ?")
            params.append(_text(book_id))
        if _text(publisher):
            conditions.append("Publisher = ?")
            params.append(_text(publisher))
        if not conditions:
            return self.get_all_books()
        sql = "SELECT * FROM book WHERE " + " AND ".join(conditions) + " ORDER BY BookId"
        return db_manager.execute_query(sql, params)

    def get_book_status(self, book_id):
        book = self.get_book_by_id(book_id)
        if book is None:
            return None
        loans = db_manager.execute_query(
            """SELECT StudentId, BorrowTime FROM user_book
               WHERE BookId = ? AND BorrowState = 1 ORDER BY BorrowTime, RecordId""",
            (book["BookId"],),
        )
        queue = db_manager.execute_query(
            """SELECT StudentId, BookingState, BorrowTime FROM user_book
               WHERE BookId = ? AND BookingState > 0 ORDER BY BookingState""",
            (book["BookId"],),
        )
        return {"book": book, "active_loans": loans, "reservations": queue}

    def get_low_stock_books(self, threshold):
        return db_manager.execute_query(
            "SELECT BookId, BookName, NumCanBorrow FROM book WHERE NumCanBorrow < ? ORDER BY NumCanBorrow, BookId",
            (threshold,),
        )

    def sync_inventory(self):
        """Recalculate available and reserved counters from the circulation records."""

        def work(conn):
            tx_exec(
                conn,
                """UPDATE book SET
                       NumCanBorrow = MAX(0, NumStorage - (
                           SELECT COUNT(*) FROM user_book ub
                           WHERE ub.BookId = book.BookId AND ub.BorrowState = 1)),
                       NumBookinged = (
                           SELECT COUNT(*) FROM user_book ub
                           WHERE ub.BookId = book.BookId AND ub.BookingState > 0)""",
            )
            return True

        ok, _ = perform_transaction(work)
        if ok:
            log_system_event("inventory_sync", "inventory counters recalculated")
        return ok


book_service = BookService()
