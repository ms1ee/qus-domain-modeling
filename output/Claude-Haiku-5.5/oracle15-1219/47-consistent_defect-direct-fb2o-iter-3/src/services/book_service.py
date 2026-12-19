"""Book catalogue management: CRUD, search, inventory and status queries."""
from services.auth_service import auth_service
from utils.database import DatabaseError, db_manager
from utils.logger import log_error, log_operation
from utils.validators import validator


class BookRuleError(Exception):
    """A business rule was violated; the message is shown to the user."""


BOOK_COLUMNS_SQL = "BookId, BookName, Auth, Category, Publisher, PublishTime, NumStorage, NumCanBorrow, NumBookinged"


def _text(value) -> str:
    return "" if value is None else str(value).strip()


def _optional(value):
    text = _text(value)
    return text if text else None


def _escape_like(text: str) -> str:
    return text.replace("\\", "\\\\").replace("%", "\\%").replace("_", "\\_")


class BookService:
    def add_book(self, book_name, book_id, auth, category=None, publisher=None, publish_time=None, num_storage=0):
        name = _text(book_name)
        bid = _text(book_id)
        author = _text(auth)
        cat = _optional(category)
        pub = _optional(publisher)
        ptime = _optional(publish_time)
        raw_stock = 0 if num_storage in (None, "") else num_storage

        checks = [
            validator.validate_book_name(name),
            validator.validate_book_id(bid),
            validator.validate_author(author),
            validator.validate_stock(raw_stock),
        ]
        if cat is not None:
            checks.append(validator.validate_category(cat))
        if pub is not None:
            checks.append(validator.validate_publisher(pub))
        if ptime is not None:
            checks.append(validator.validate_date(ptime))
        for valid, error in checks:
            if not valid:
                return False, error
        stock = int(str(raw_stock).strip())
        try:
            if db_manager.execute_query("SELECT 1 FROM book WHERE BookId = ?", (bid,)):
                return False, f"A book with ID '{bid}' already exists."
            db_manager.execute_update(
                "INSERT INTO book (BookName, BookId, Auth, Category, Publisher, PublishTime, "
                "NumStorage, NumCanBorrow, NumBookinged) VALUES (?, ?, ?, ?, ?, ?, ?, ?, 0)",
                (name, bid, author, cat, pub, ptime, stock, stock),
            )
        except DatabaseError:
            return False, "Could not add the book due to a database error."
        log_operation("add_book", auth_service.actor(), f"book_id={bid} title={name} stock={stock}")
        return True, f"Book '{name}' (ID: {bid}) added with {stock} copies."

    def get_book_by_id(self, book_id):
        bid = _text(book_id)
        if not bid:
            return None
        try:
            rows = db_manager.execute_query("SELECT * FROM book WHERE BookId = ?", (bid,))
        except DatabaseError:
            return None
        return rows[0] if rows else None

    def get_all_books(self) -> list:
        try:
            return db_manager.execute_query(f"SELECT {BOOK_COLUMNS_SQL} FROM book ORDER BY BookName, BookId")
        except DatabaseError:
            return []

    def update_book(self, book_id, **fields):
        bid = _text(book_id)
        if not fields:
            return False, "No changes were provided."
        assignments = {}
        for key, value in fields.items():
            if key == "book_name":
                valid, error = validator.validate_book_name(value)
                if not valid:
                    return False, error
                assignments["BookName"] = _text(value)
            elif key == "auth":
                valid, error = validator.validate_author(value)
                if not valid:
                    return False, error
                assignments["Auth"] = _text(value)
            elif key in ("category", "publisher", "publish_time"):
                column = {"category": "Category", "publisher": "Publisher", "publish_time": "PublishTime"}[key]
                norm = _optional(value)
                if norm is not None:
                    checker = {
                        "category": validator.validate_category,
                        "publisher": validator.validate_publisher,
                        "publish_time": validator.validate_date,
                    }[key]
                    valid, error = checker(norm)
                    if not valid:
                        return False, error
                assignments[column] = norm
            elif key == "num_storage":
                valid, error = validator.validate_stock(value)
                if not valid:
                    return False, error
                assignments["NumStorage"] = int(str(value).strip())
            else:
                return False, f"Field '{key}' cannot be modified."

        try:
            with db_manager.transaction() as conn:
                book = conn.execute("SELECT * FROM book WHERE BookId = ?", (bid,)).fetchone()
                if book is None:
                    raise BookRuleError("Book not found.")
                if "NumStorage" in assignments:
                    new_total = assignments["NumStorage"]
                    on_loan = int(book["NumStorage"]) - int(book["NumCanBorrow"])
                    if new_total < on_loan:
                        raise BookRuleError(f"Stock cannot be lower than the {on_loan} copies currently on loan.")
                    if new_total < int(book["NumBookinged"]):
                        raise BookRuleError(
                            f"Stock cannot be lower than the {book['NumBookinged']} pending reservations."
                        )
                    assignments["NumCanBorrow"] = new_total - on_loan
                set_clause = ", ".join(f"{column} = ?" for column in assignments)
                params = list(assignments.values()) + [bid]
                conn.execute(
                    f"UPDATE book SET {set_clause}, UpdateTime = CURRENT_TIMESTAMP WHERE BookId = ?",
                    params,
                )
        except BookRuleError as exc:
            return False, str(exc)
        except Exception as exc:
            log_error("update_book", f"{bid}: {exc}")
            return False, "Could not update the book due to a database error."
        log_operation("update_book", auth_service.actor(), f"book_id={bid} fields={sorted(assignments)}")
        return True, f"Book '{bid}' has been updated successfully."

    def delete_book(self, book_id):
        bid = _text(book_id)
        try:
            with db_manager.transaction() as conn:
                book = conn.execute("SELECT BookName FROM book WHERE BookId = ?", (bid,)).fetchone()
                if book is None:
                    raise BookRuleError("Book not found.")
                records = int(
                    conn.execute("SELECT COUNT(*) AS c FROM user_book WHERE BookId = ?", (bid,)).fetchone()["c"]
                )
                if records:
                    raise BookRuleError("This book has circulation records and cannot be deleted.")
                conn.execute("DELETE FROM book WHERE BookId = ?", (bid,))
                title = book["BookName"]
        except BookRuleError as exc:
            return False, str(exc)
        except Exception as exc:
            log_error("delete_book", f"{bid}: {exc}")
            return False, "Deletion failed due to a database error."
        log_operation("delete_book", auth_service.actor(), f"book_id={bid} title={title} deleted")
        return True, f"Book '{title}' (ID: {bid}) has been deleted."

    def search_books(self, title=None, author=None, category=None, book_id=None, publisher=None) -> list:
        """Multi-condition search. Title is a fuzzy (partial) match; other criteria are exact matches.
        With no criteria, all books are returned."""
        conditions = []
        params = []
        title_text = _text(title)
        if title_text:
            conditions.append("BookName LIKE ? ESCAPE '\\'")
            params.append(f"%{_escape_like(title_text)}%")
        for column, value in (("Auth", author), ("Category", category), ("BookId", book_id), ("Publisher", publisher)):
            text = _text(value)
            if text:
                conditions.append(f"{column} = ?")
                params.append(text)
        sql = f"SELECT {BOOK_COLUMNS_SQL} FROM book"
        if conditions:
            sql += " WHERE " + " AND ".join(conditions)
        sql += " ORDER BY BookName, BookId"
        try:
            return db_manager.execute_query(sql, params)
        except DatabaseError:
            return []

    def get_book_status(self, book_id):
        """Detailed book information with its circulation status. Returns None if not found."""
        book = self.get_book_by_id(book_id)
        if book is None:
            return None
        bid = book["BookId"]
        try:
            on_loan = db_manager.execute_query(
                "SELECT StudentId, BorrowTime FROM user_book WHERE BookId = ? AND BorrowState = 1 ORDER BY BorrowTime",
                (bid,),
            )
            reservations = db_manager.execute_query(
                "SELECT StudentId, BookingState AS QueueNumber FROM user_book "
                "WHERE BookId = ? AND BorrowState = 0 AND BookingState > 0 ORDER BY BookingState",
                (bid,),
            )
            times = int(
                db_manager.execute_query(
                    "SELECT COUNT(*) AS c FROM user_book WHERE BookId = ? AND BookingState = 0", (bid,)
                )[0]["c"]
            )
        except DatabaseError:
            return None
        return {"book": book, "on_loan": on_loan, "reservations": reservations, "times_borrowed": times}


book_service = BookService()
