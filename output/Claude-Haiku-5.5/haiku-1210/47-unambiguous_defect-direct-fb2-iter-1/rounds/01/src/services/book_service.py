"""Book catalogue service: CRUD, multi-condition search, status and stock rules."""

import sqlite3

from services.auth_service import auth_service
from utils.database import db_manager
from utils.errors import BusinessError, DatabaseError, safe_result
from utils.logger import log_operation
from utils.validators import validator

_DB_ERRORS = (DatabaseError, sqlite3.Error)


def _escape_like(text):
    return text.replace("\\", "\\\\").replace("%", "\\%").replace("_", "\\_")


class BookService:
    """Business operations on the book table."""

    def get_book_by_id(self, book_id):
        bid = validator.clean(book_id)
        if not bid:
            return None
        try:
            rows = db_manager.execute_query("SELECT * FROM book WHERE BookId = ?", (bid,))
        except _DB_ERRORS:
            return None
        return rows[0] if rows else None

    def get_all_books(self):
        try:
            return db_manager.execute_query("SELECT * FROM book ORDER BY BookName, BookId")
        except _DB_ERRORS:
            return []

    def count_books(self):
        try:
            rows = db_manager.execute_query("SELECT COUNT(*) AS total FROM book")
            return int(rows[0]["total"] or 0)
        except _DB_ERRORS:
            return 0

    def search_books(self, title=None, author=None, category=None, book_id=None, publisher=None):
        """Multi-condition search (all supplied conditions must match).

        title: fuzzy match (contains). Other fields: exact match. No conditions returns all books.
        """
        clauses, params = [], []
        keyword = validator.clean(title)
        if keyword:
            clauses.append(r"BookName LIKE ? ESCAPE '\'")
            params.append("%" + _escape_like(keyword) + "%")
        for column, value in (("Auth", author), ("Category", category),
                              ("BookId", book_id), ("Publisher", publisher)):
            cleaned = validator.clean(value)
            if cleaned:
                clauses.append(f"{column} = ?")
                params.append(cleaned)
        sql = "SELECT * FROM book"
        if clauses:
            sql += " WHERE " + " AND ".join(clauses)
        sql += " ORDER BY BookName, BookId"
        try:
            return db_manager.execute_query(sql, tuple(params))
        except _DB_ERRORS:
            return []

    @safe_result
    def add_book(self, book_name, book_id, auth, category=None, publisher=None,
                 publish_time=None, num_storage=0):
        name = validator.clean(book_name)
        bid = validator.clean(book_id)
        author = validator.clean(auth)
        cat = validator.clean(category)
        pub = validator.clean(publisher)
        pub_time = validator.clean(publish_time)
        stock_input = 0 if num_storage in (None, "") else num_storage
        checks = [
            validator.validate_book_title(name),
            validator.validate_book_id(bid),
            validator.validate_author(author),
            validator.validate_category(cat, required=False),
            validator.validate_publisher(pub, required=False),
            validator.validate_stock(stock_input),
        ]
        if pub_time:
            checks.append(validator.validate_date(pub_time))
        for ok, msg in checks:
            if not ok:
                raise BusinessError(msg)
        stock = validator.to_int(stock_input)
        with db_manager.transaction() as tx:
            if tx.query_one("SELECT BookId FROM book WHERE BookId = ?", (bid,)) is not None:
                raise BusinessError(
                    f"Book ID '{bid}' already exists. Use the update function to change its information."
                )
            tx.execute(
                "INSERT INTO book (BookName, BookId, Auth, Category, Publisher, PublishTime, "
                "NumStorage, NumCanBorrow, NumBookinged) VALUES (?, ?, ?, ?, ?, ?, ?, ?, 0)",
                (name, bid, author, cat or None, pub or None, pub_time or None, stock, stock),
            )
        log_operation("BOOK_ADD", auth_service.actor_id(), f"added book {bid} '{name}' stock={stock}")
        return f"Book '{name}' (ID {bid}) added with {stock} copies."

    @safe_result
    def update_book(self, book_id, book_name=None, auth=None, category=None, publisher=None,
                    publish_time=None, num_storage=None):
        """Update fields. None keeps a value; an empty string clears an optional field."""
        bid = validator.clean(book_id)
        assignments, params, changed = [], [], []
        if book_name is not None:
            value = validator.clean(book_name)
            ok, msg = validator.validate_book_title(value)
            if not ok:
                raise BusinessError(msg)
            assignments.append("BookName = ?")
            params.append(value)
            changed.append("title")
        if auth is not None:
            value = validator.clean(auth)
            ok, msg = validator.validate_author(value)
            if not ok:
                raise BusinessError(msg)
            assignments.append("Auth = ?")
            params.append(value)
            changed.append("author")
        if category is not None:
            value = validator.clean(category)
            if value:
                ok, msg = validator.validate_category(value, required=False)
                if not ok:
                    raise BusinessError(msg)
            assignments.append("Category = ?")
            params.append(value or None)
            changed.append("category")
        if publisher is not None:
            value = validator.clean(publisher)
            if value:
                ok, msg = validator.validate_publisher(value, required=False)
                if not ok:
                    raise BusinessError(msg)
            assignments.append("Publisher = ?")
            params.append(value or None)
            changed.append("publisher")
        if publish_time is not None:
            value = validator.clean(publish_time)
            ok, msg = validator.validate_date(value, required=False)
            if not ok:
                raise BusinessError(msg)
            assignments.append("PublishTime = ?")
            params.append(value or None)
            changed.append("publication date")
        new_stock = None
        if num_storage is not None:
            ok, msg = validator.validate_stock(num_storage)
            if not ok:
                raise BusinessError(msg)
            new_stock = validator.to_int(num_storage)
            changed.append("stock")
        if not assignments and new_stock is None:
            raise BusinessError("No changes were provided.")
        with db_manager.transaction() as tx:
            book = tx.query_one("SELECT * FROM book WHERE BookId = ?", (bid,))
            if book is None:
                raise BusinessError("Book not found.")
            if new_stock is not None:
                on_loan = int(book["NumStorage"] or 0) - int(book["NumCanBorrow"] or 0)
                if new_stock < on_loan:
                    raise BusinessError(
                        f"Stock cannot be set below {on_loan}: that many copies are currently on loan."
                    )
                queued = int(book["NumBookinged"] or 0)
                if new_stock < queued:
                    raise BusinessError(
                        f"Stock cannot be set below {queued}: that many reservations are queued."
                    )
                assignments.extend(["NumStorage = ?", "NumCanBorrow = ?"])
                params.extend([new_stock, new_stock - on_loan])
            assignments.append("UpdateTime = CURRENT_TIMESTAMP")
            tx.execute(
                f"UPDATE book SET {', '.join(assignments)} WHERE BookId = ?",
                tuple(params + [bid]),
            )
        log_operation("BOOK_UPDATE", auth_service.actor_id(), f"updated {bid}: {', '.join(changed)}")
        return f"Book {bid} updated successfully ({', '.join(changed)})."

    @safe_result
    def delete_book(self, book_id):
        """Delete a book. Only allowed when no copy is on loan and no reservation is queued."""
        bid = validator.clean(book_id)
        with db_manager.transaction() as tx:
            book = tx.query_one("SELECT * FROM book WHERE BookId = ?", (bid,))
            if book is None:
                raise BusinessError("Book not found.")
            active = tx.query_one(
                "SELECT COUNT(*) AS c FROM user_book WHERE BookId = ? AND BorrowState = 1", (bid,)
            )["c"]
            if active:
                raise BusinessError(f"Cannot delete: {active} copy(ies) are currently on loan.")
            if int(book["NumBookinged"] or 0) > 0:
                raise BusinessError("Cannot delete: the book has reservations in the queue.")
            if int(book["NumCanBorrow"] or 0) != int(book["NumStorage"] or 0):
                raise BusinessError("Cannot delete: not all copies are in stock.")
            tx.execute("DELETE FROM user_book WHERE BookId = ?", (bid,))
            tx.execute("DELETE FROM book WHERE BookId = ?", (bid,))
        log_operation("BOOK_DELETE", auth_service.actor_id(), f"deleted book {bid}")
        return f"Book '{book['BookName']}' (ID {bid}) has been deleted."

    def get_book_status(self, book_id):
        """Return book details with loans, reservation queue and history, or None."""
        book = self.get_book_by_id(book_id)
        if book is None:
            return None
        try:
            rows = db_manager.execute_query(
                "SELECT ub.StudentId, u.Name, ub.BorrowTime, ub.ReturnTime, "
                "ub.BorrowState, ub.BookingState "
                "FROM user_book ub JOIN user u ON u.StudentId = ub.StudentId "
                "WHERE ub.BookId = ? ORDER BY ub.BorrowTime, ub.StudentId",
                (book["BookId"],),
            )
        except _DB_ERRORS:
            return None
        active = [r for r in rows if int(r["BorrowState"] or 0) == 1]
        reservations = sorted(
            [r for r in rows if int(r["BookingState"] or 0) > 0],
            key=lambda r: int(r["BookingState"]),
        )
        history = [r for r in rows if int(r["BorrowState"] or 0) == 0 and r["ReturnTime"]]
        return {"book": book, "active_loans": active, "reservations": reservations, "history": history}


book_service = BookService()
