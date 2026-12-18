"""Book catalogue services. Book IDs are unique (PRD 3.2.2)."""
import datetime

from config.settings import due_date_for, is_overdue
from services.auth_service import auth_service
from utils.database import DatabaseError, db_manager, tx_query, tx_update
from utils.logger import log_operation
from utils.validators import validator

BOOK_COLUMNS = (
    "BookRowId, BookName, BookId, Auth, Category, Publisher, PublishTime, "
    "NumStorage, NumCanBorrow, NumBookinged, CreateTime, UpdateTime"
)


def _clean(value):
    return "" if value is None else str(value).strip()


def _optional(value):
    text = _clean(value)
    return text if text else None


def _date_text(value):
    """Normalize a date/datetime object or string to its YYYY-MM-DD text form."""
    if isinstance(value, datetime.datetime):
        return value.date().isoformat()
    if isinstance(value, datetime.date):
        return value.isoformat()
    return _clean(value)


def _first_error(*results):
    for ok, msg in results:
        if not ok:
            return msg
    return None


class BookService:
    """Book CRUD and queries.

    NumStorage is the total number of copies of a book. NumCanBorrow is the number of
    copies currently on the shelf. NumBookinged is the reservation queue length.
    """

    def add_book(self, book_name, book_id, auth, category=None, publisher=None, publish_time=None, num_storage=0):
        """Add a book with all 7 parameters. Book IDs must be unique. Returns (success, message)."""
        stock_raw = "0" if _clean(num_storage) == "" else _clean(num_storage)
        publish_text = _date_text(publish_time)
        error = _first_error(
            validator.validate_book_title(book_name),
            validator.validate_book_id(book_id),
            validator.validate_author(auth),
            validator.validate_category(category),
            validator.validate_publisher(publisher),
            validator.validate_non_negative_int(stock_raw, "Stock quantity"),
        )
        if error is None and publish_text:
            error = validator.validate_date(publish_text)
        if error:
            return False, error

        title = _clean(book_name)
        bid = _clean(book_id)
        author = _clean(auth)
        copies = int(stock_raw)
        try:
            existing = db_manager.execute_query("SELECT COUNT(*) AS n FROM book WHERE BookId = ?", (bid,))[0]["n"]
            if existing:
                return False, "This book ID already exists. Book IDs must be unique."
            db_manager.execute_update(
                "INSERT INTO book (BookName, BookId, Auth, Category, Publisher, PublishTime, "
                "NumStorage, NumCanBorrow, NumBookinged) VALUES (?, ?, ?, ?, ?, ?, ?, ?, 0)",
                (title, bid, author, _optional(category), _optional(publisher), _optional(publish_text), copies, copies),
            )
        except DatabaseError:
            return False, "Could not save the book. Please try again."
        log_operation("add_book", auth_service.current_actor(), f"book_id={bid}; title={title}; copies={copies}")
        return True, f"Book '{title}' (ID: {bid}) added successfully with {copies} copies."

    def get_book_by_id(self, book_id):
        """Return the book record for this book ID, or None."""
        try:
            rows = db_manager.execute_query(
                f"SELECT {BOOK_COLUMNS} FROM book WHERE BookId = ? ORDER BY BookRowId LIMIT 1",
                (_clean(book_id),),
            )
        except DatabaseError:
            return None
        return rows[0] if rows else None

    def get_all_books(self):
        try:
            return db_manager.execute_query(f"SELECT {BOOK_COLUMNS} FROM book ORDER BY BookId, BookRowId")
        except DatabaseError:
            return []

    def search_books(self, title=None, author=None, category=None, book_id=None, publisher=None):
        """Multi-condition search (all supplied conditions must match).

        title is a fuzzy (partial) match; author, category, book_id and publisher are exact matches.
        """
        conditions = []
        params = []
        if _clean(title):
            escaped = _clean(title).replace("\\", "\\\\").replace("%", "\\%").replace("_", "\\_")
            conditions.append("BookName LIKE ? ESCAPE '\\'")
            params.append(f"%{escaped}%")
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

        where = f" WHERE {' AND '.join(conditions)}" if conditions else ""
        try:
            return db_manager.execute_query(
                f"SELECT {BOOK_COLUMNS} FROM book{where} ORDER BY BookName, BookRowId", params
            )
        except DatabaseError:
            return []

    def update_book(self, book_id, book_name=None, auth=None, category=None, publisher=None,
                    publish_time=None, num_storage=None):
        """Update selected fields of the book. None means unchanged; an empty string clears optional fields.

        Changing num_storage adjusts the available count by the same delta.
        """
        bid = _clean(book_id)
        changes = {}
        if book_name is not None:
            ok, msg = validator.validate_book_title(book_name)
            if not ok:
                return False, msg
            changes["BookName"] = _clean(book_name)
        if auth is not None:
            ok, msg = validator.validate_author(auth)
            if not ok:
                return False, msg
            changes["Auth"] = _clean(auth)
        if category is not None:
            ok, msg = validator.validate_category(category)
            if not ok:
                return False, msg
            changes["Category"] = _optional(category)
        if publisher is not None:
            ok, msg = validator.validate_publisher(publisher)
            if not ok:
                return False, msg
            changes["Publisher"] = _optional(publisher)
        if publish_time is not None:
            publish_text = _date_text(publish_time)
            if publish_text:
                ok, msg = validator.validate_date(publish_text)
                if not ok:
                    return False, msg
            changes["PublishTime"] = _optional(publish_text)
        stock = None
        if num_storage is not None:
            ok, msg = validator.validate_non_negative_int(num_storage, "Stock quantity")
            if not ok:
                return False, msg
            stock = int(_clean(num_storage))
        if not changes and stock is None:
            return False, "No changes were specified."

        try:
            with db_manager.transaction() as conn:
                rows = tx_query(
                    conn,
                    "SELECT BookRowId, NumStorage, NumCanBorrow, NumBookinged FROM book "
                    "WHERE BookId = ? ORDER BY BookRowId LIMIT 1",
                    (bid,),
                )
                if not rows:
                    return False, "Book not found."
                row = rows[0]
                total = int(row["NumStorage"] or 0)
                available = int(row["NumCanBorrow"] or 0)
                reserved = int(row["NumBookinged"] or 0)
                if stock is not None:
                    borrowed = total - available
                    if stock < borrowed:
                        return False, f"Stock cannot be lower than the {borrowed} copies currently on loan."
                    if reserved > stock:
                        return False, f"Stock cannot be lower than the {reserved} pending reservations."
                    changes["NumStorage"] = stock
                    changes["NumCanBorrow"] = stock - borrowed
                assignments = ", ".join(f"{column} = ?" for column in changes)
                tx_update(
                    conn,
                    f"UPDATE book SET {assignments}, UpdateTime = CURRENT_TIMESTAMP WHERE BookRowId = ?",
                    [*changes.values(), row["BookRowId"]],
                )
        except DatabaseError:
            return False, "Could not update the book. Please try again."
        log_operation("update_book", auth_service.current_actor(), f"book_id={bid}; fields={list(changes)}")
        return True, f"Book '{bid}' updated successfully."

    def delete_book(self, book_id):
        """Delete a book that has no circulation records. Returns (success, message)."""
        bid = _clean(book_id)
        ok, msg = validator.validate_book_id(bid)
        if not ok:
            return False, msg
        try:
            with db_manager.transaction() as conn:
                rows = tx_query(
                    conn, "SELECT BookName FROM book WHERE BookId = ? ORDER BY BookRowId LIMIT 1", (bid,)
                )
                if not rows:
                    return False, "Book not found."
                title = rows[0]["BookName"]
                records = tx_query(conn, "SELECT COUNT(*) AS n FROM user_book WHERE BookId = ?", (bid,))
                if records[0]["n"] > 0:
                    return False, "This book has circulation records and cannot be deleted."
                tx_update(conn, "DELETE FROM book WHERE BookId = ?", (bid,))
        except DatabaseError:
            return False, "Could not delete the book. Please try again."
        log_operation("delete_book", auth_service.current_actor(), f"book_id={bid}; title={title}")
        return True, f"Book '{title}' (ID: {bid}) has been deleted."

    def get_book_status(self, book_id):
        """Return book details with current loans and reservation queue, or None if not found."""
        book = self.get_book_by_id(book_id)
        if book is None:
            return None
        try:
            loans = db_manager.execute_query(
                "SELECT ub.StudentId, u.Name AS Name, ub.BorrowTime FROM user_book ub "
                "LEFT JOIN user u ON u.StudentId = ub.StudentId "
                "WHERE ub.BookId = ? AND ub.BorrowState = 1 ORDER BY ub.BorrowTime",
                (book["BookId"],),
            )
            reservations = db_manager.execute_query(
                "SELECT ub.StudentId, u.Name AS Name, ub.BookingState FROM user_book ub "
                "LEFT JOIN user u ON u.StudentId = ub.StudentId "
                "WHERE ub.BookId = ? AND ub.BookingState > 0 ORDER BY ub.BookingState",
                (book["BookId"],),
            )
        except DatabaseError:
            return None
        for loan in loans:
            loan["DueDate"] = due_date_for(loan["BorrowTime"])
            loan["Overdue"] = "YES" if is_overdue(loan["DueDate"]) else "no"
        return {"book": book, "loans": loans, "reservations": reservations}


book_service = BookService()
