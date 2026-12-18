"""Book catalogue service: CRUD, search, inventory fields and low-stock queries."""
from config.settings import LOW_STOCK_THRESHOLD
from services.auth_service import auth_service
from utils.database import DB_ERRORS, db_manager
from utils.logger import log_error, log_operation
from utils.validators import clean_text, validator

DB_FAILURE_MESSAGE = "A database error occurred. Please try again later."


def _get_book_row(conn, book_id):
    row = conn.execute("SELECT * FROM book WHERE BookId = ?", (book_id,)).fetchone()
    return dict(row) if row else None


def _parse_stock(value):
    """Return (True, int) for a valid non-negative stock value, or (False, message)."""
    if isinstance(value, bool):
        return False, "Stock quantity must be a non-negative integer."
    text = str(value) if isinstance(value, int) else clean_text(value)
    if text == "":
        return True, 0
    ok, error = validator.validate_non_negative_int(text)
    if not ok:
        return False, error
    return True, int(text)


def _like_escape(text):
    return text.replace("\\", "\\\\").replace("%", "\\%").replace("_", "\\_")


class BookService:
    def add_book(self, book_name, book_id, auth, category=None, publisher=None, publish_time=None, num_storage=0):
        name = clean_text(book_name)
        bid = clean_text(book_id)
        author = clean_text(auth)
        cat = clean_text(category) or None
        pub = clean_text(publisher) or None
        ptime = clean_text(publish_time) or None

        checks = [
            validator.validate_book_title(name),
            validator.validate_book_id(bid),
            validator.validate_author(author),
            validator.validate_category(cat or ""),
            validator.validate_publisher(pub or ""),
            validator.validate_optional_date(ptime or ""),
        ]
        for ok, error in checks:
            if not ok:
                return False, error
        ok, stock = _parse_stock(num_storage)
        if not ok:
            return False, stock

        try:
            with db_manager.transaction() as conn:
                if _get_book_row(conn, bid) is not None:
                    return False, f"Book ID {bid} already exists. Use the update function to modify it."
                conn.execute(
                    "INSERT INTO book (BookName, BookId, Auth, Category, Publisher, PublishTime, "
                    "NumStorage, NumCanBorrow, NumBookinged) VALUES (?, ?, ?, ?, ?, ?, ?, ?, 0)",
                    (name, bid, author, cat, pub, ptime, stock, stock),
                )
        except DB_ERRORS as exc:
            log_error("add_book", f"{bid}: {exc}")
            return False, DB_FAILURE_MESSAGE

        log_operation("add_book", auth_service.operator_id(), f"book={bid} title={name} stock={stock}")
        return True, f"Book '{name}' (ID: {bid}) added successfully with {stock} copies."

    def get_book_by_id(self, book_id):
        try:
            rows = db_manager.execute_query("SELECT * FROM book WHERE BookId = ?", (clean_text(book_id),))
        except DB_ERRORS:
            return None
        return rows[0] if rows else None

    def get_all_books(self):
        try:
            return db_manager.execute_query("SELECT * FROM book ORDER BY BookName, BookId")
        except DB_ERRORS:
            return []

    def count_books(self):
        try:
            return db_manager.execute_query("SELECT COUNT(*) AS c FROM book")[0]["c"]
        except DB_ERRORS:
            return 0

    def search_books(self, title=None, author=None, category=None, book_id=None, publisher=None):
        """Multi-condition search. Title is a fuzzy match; other fields are exact matches."""
        clauses, params = [], []
        if clean_text(title):
            clauses.append("BookName LIKE ? ESCAPE '\\'")
            params.append(f"%{_like_escape(clean_text(title))}%")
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
        sql = "SELECT * FROM book"
        if clauses:
            sql += " WHERE " + " AND ".join(clauses)
        sql += " ORDER BY BookName, BookId"
        try:
            return db_manager.execute_query(sql, params)
        except DB_ERRORS:
            return []

    def update_book(self, book_id, book_name=None, auth=None, category=None, publisher=None,
                    publish_time=None, num_storage=None):
        """Update book fields. None means unchanged.

        num_storage is the total number of copies; copies currently on loan are kept out of stock.
        """
        bid = clean_text(book_id)
        updates = {}
        if book_name is not None:
            ok, error = validator.validate_book_title(book_name)
            if not ok:
                return False, error
            updates["BookName"] = clean_text(book_name)
        if auth is not None:
            ok, error = validator.validate_author(auth)
            if not ok:
                return False, error
            updates["Auth"] = clean_text(auth)
        if category is not None:
            ok, error = validator.validate_category(category)
            if not ok:
                return False, error
            updates["Category"] = clean_text(category) or None
        if publisher is not None:
            ok, error = validator.validate_publisher(publisher)
            if not ok:
                return False, error
            updates["Publisher"] = clean_text(publisher) or None
        if publish_time is not None:
            ok, error = validator.validate_optional_date(publish_time)
            if not ok:
                return False, error
            updates["PublishTime"] = clean_text(publish_time) or None
        total = None
        if num_storage is not None:
            ok, value = _parse_stock(num_storage)
            if not ok:
                return False, value
            total = value
        if not updates and total is None:
            return False, "No changes were provided."

        try:
            with db_manager.transaction() as conn:
                book = _get_book_row(conn, bid)
                if book is None:
                    return False, f"Book ID {bid} does not exist."
                if total is not None:
                    loaned = conn.execute(
                        "SELECT COUNT(*) AS c FROM user_book WHERE BookId = ? AND BorrowState = 1", (bid,)
                    ).fetchone()["c"]
                    if total < loaned:
                        return False, f"Total copies cannot be lower than the {loaned} copy(ies) currently on loan."
                    if total < book["NumBookinged"]:
                        return False, f"Total copies cannot be lower than the {book['NumBookinged']} pending reservation(s)."
                    stock = total - loaned
                    updates["NumStorage"] = stock
                    updates["NumCanBorrow"] = stock
                set_clause = ", ".join(f"{column} = ?" for column in updates)
                conn.execute(
                    f"UPDATE book SET {set_clause}, UpdateTime = CURRENT_TIMESTAMP WHERE BookId = ?",
                    [*updates.values(), bid],
                )
        except DB_ERRORS as exc:
            log_error("update_book", f"{bid}: {exc}")
            return False, DB_FAILURE_MESSAGE

        log_operation("update_book", auth_service.operator_id(), f"book={bid} fields={','.join(updates.keys())}")
        return True, f"Book {bid} updated successfully. Modification saved to the database."

    def delete_book(self, book_id):
        """Delete a book that has no active loans and no reservations."""
        bid = clean_text(book_id)
        try:
            with db_manager.transaction() as conn:
                book = _get_book_row(conn, bid)
                if book is None:
                    return False, f"Book ID {bid} does not exist."
                active = conn.execute(
                    "SELECT COUNT(*) AS c FROM user_book WHERE BookId = ? AND (BorrowState = 1 OR BookingState > 0)",
                    (bid,),
                ).fetchone()["c"]
                if active > 0:
                    return False, (
                        f"Book '{book['BookName']}' cannot be deleted while it has {active} active loan(s) "
                        "or reservation(s)."
                    )
                conn.execute("DELETE FROM user_book WHERE BookId = ?", (bid,))
                conn.execute("DELETE FROM book WHERE BookId = ?", (bid,))
        except DB_ERRORS as exc:
            log_error("delete_book", f"{bid}: {exc}")
            return False, DB_FAILURE_MESSAGE

        log_operation("delete_book", auth_service.operator_id(), f"book={bid} deleted")
        return True, f"Book '{book['BookName']}' (ID: {bid}) has been deleted."

    def get_low_stock_books(self, threshold=LOW_STOCK_THRESHOLD):
        """Books whose stock quantity is below the threshold."""
        try:
            return db_manager.execute_query(
                "SELECT BookId, BookName, NumStorage, NumCanBorrow FROM book "
                "WHERE NumStorage < ? ORDER BY NumStorage, BookName",
                (threshold,),
            )
        except DB_ERRORS:
            return []


book_service = BookService()
