"""Book catalogue management: CRUD, search, status and inventory fields."""

import datetime

from config.settings import LOAN_PERIOD_DAYS
from services.auth_service import auth_service
from utils.database import DatabaseError, db_manager
from utils.logger import log_operation
from utils.validators import validator

SEARCH_FIELDS = {
    "title": ("BookName", "like"),
    "author": ("Auth", "eq"),
    "category": ("Category", "eq"),
    "book_id": ("BookId", "eq"),
    "publisher": ("Publisher", "eq"),
}

UPDATE_COLUMNS = {
    "book_name": "BookName",
    "book_id": "BookId",
    "auth": "Auth",
    "category": "Category",
    "publisher": "Publisher",
    "publish_time": "PublishTime",
    "num_storage": "NumStorage",
}


def _escape_like(text):
    return text.replace("!", "!!").replace("%", "!%").replace("_", "!_")


def _opt(value):
    if value is None:
        return None
    text = str(value).strip()
    return text or None


class BookService:
    """Business operations on the book table (one row per book record/copy batch)."""

    def add_book(self, book_name, book_id, auth, category=None, publisher=None, publish_time=None, num_storage=0):
        for ok, err in (
            validator.validate_book_name(book_name),
            validator.validate_book_id(book_id),
            validator.validate_author(auth),
            validator.validate_category(category),
            validator.validate_publisher(publisher),
        ):
            if not ok:
                return False, err
        if _opt(publish_time) is not None:
            ok, err = validator.validate_date(publish_time)
            if not ok:
                return False, err
        ok, err = validator.validate_stock(num_storage)
        if not ok:
            return False, err
        stock = int(str(num_storage).strip())
        values = (
            book_name.strip(),
            book_id.strip(),
            auth.strip(),
            _opt(category),
            _opt(publisher),
            _opt(publish_time),
            stock,
            stock,
        )
        try:
            with db_manager.transaction() as conn:
                cursor = conn.execute(
                    "INSERT INTO book (BookName, BookId, Auth, Category, Publisher, PublishTime, "
                    "NumStorage, NumCanBorrow, NumBookinged) VALUES (?, ?, ?, ?, ?, ?, ?, ?, 0)",
                    values,
                )
                row_id = cursor.lastrowid
        except DatabaseError as exc:
            return False, str(exc)
        log_operation("add_book", auth_service.actor_id(),
                      f"added book {book_id.strip()} '{book_name.strip()}' (record {row_id}, stock {stock})")
        return True, f"Book '{book_name.strip()}' added successfully (record number {row_id})."

    def get_books_by_id(self, book_id):
        return db_manager.execute_query(
            "SELECT * FROM book WHERE BookId = ? ORDER BY BookRowId", (str(book_id).strip(),)
        )

    def get_book_by_id(self, book_id):
        rows = self.get_books_by_id(book_id)
        return rows[0] if rows else None

    def get_book_by_row_id(self, book_row_id):
        rows = db_manager.execute_query("SELECT * FROM book WHERE BookRowId = ?", (book_row_id,))
        return rows[0] if rows else None

    def get_all_books(self):
        return db_manager.execute_query("SELECT * FROM book ORDER BY BookName, BookRowId")

    def search_books(self, criteria, keyword):
        """Search books. criteria: title (fuzzy), author, category, book_id, publisher (exact)."""
        field = SEARCH_FIELDS.get(criteria)
        text = (keyword or "").strip()
        if field is None or not text:
            return []
        column, mode = field
        if mode == "like":
            sql = f"SELECT * FROM book WHERE {column} LIKE ? ESCAPE '!' ORDER BY BookName, BookRowId"
            params = (f"%{_escape_like(text)}%",)
        else:
            sql = f"SELECT * FROM book WHERE {column} = ? ORDER BY BookName, BookRowId"
            params = (text,)
        return db_manager.execute_query(sql, params)

    def update_book(self, book_row_id, updates):
        """Update a book record. updates keys: book_name, book_id, auth, category, publisher, publish_time, num_storage."""
        if not updates:
            return False, "No changes were provided."
        checkers = {
            "book_name": validator.validate_book_name,
            "book_id": validator.validate_book_id,
            "auth": validator.validate_author,
            "category": validator.validate_category,
            "publisher": validator.validate_publisher,
            "publish_time": validator.validate_date,
            "num_storage": validator.validate_stock,
        }
        for key, value in updates.items():
            if key not in checkers:
                return False, f"Unknown field: {key}"
            ok, err = checkers[key](value)
            if not ok:
                return False, err
        try:
            with db_manager.transaction() as conn:
                row = conn.execute("SELECT * FROM book WHERE BookRowId = ?", (book_row_id,)).fetchone()
                if row is None:
                    return False, "Book record not found."
                row = dict(row)
                loaned = row["NumStorage"] - row["NumCanBorrow"]
                assignments = {}
                for key, value in updates.items():
                    if key == "num_storage":
                        stock = int(str(value).strip())
                        if stock < loaned:
                            return False, f"Stock cannot be lower than the {loaned} copy(ies) currently on loan."
                        assignments["NumStorage"] = stock
                        assignments["NumCanBorrow"] = stock - loaned
                    elif key == "book_id":
                        new_id = value.strip()
                        if new_id != row["BookId"]:
                            used = conn.execute(
                                "SELECT COUNT(*) AS c FROM user_book WHERE BookId = ?", (row["BookId"],)
                            ).fetchone()["c"]
                            if used:
                                return False, "The book ID cannot be changed because this book has circulation records."
                        assignments["BookId"] = new_id
                    elif key == "publish_time":
                        assignments["PublishTime"] = value.strip()
                    else:
                        assignments[UPDATE_COLUMNS[key]] = value.strip()
                if not assignments:
                    return False, "No changes were provided."
                set_clause = ", ".join(f"{column} = ?" for column in assignments)
                conn.execute(
                    f"UPDATE book SET {set_clause}, UpdateTime = CURRENT_TIMESTAMP WHERE BookRowId = ?",
                    (*assignments.values(), book_row_id),
                )
        except DatabaseError as exc:
            return False, str(exc)
        log_operation("update_book", auth_service.actor_id(),
                      f"updated book record {book_row_id}: {', '.join(updates)}")
        return True, "Book information updated successfully."

    def delete_book(self, book_id):
        """Delete all records of a book ID. Only allowed when no circulation records exist."""
        bid = (book_id or "").strip()
        if not bid:
            return False, "Book ID cannot be empty."
        try:
            with db_manager.transaction() as conn:
                count = conn.execute("SELECT COUNT(*) AS c FROM book WHERE BookId = ?", (bid,)).fetchone()["c"]
                if count == 0:
                    return False, f"Book '{bid}' was not found."
                records = conn.execute(
                    "SELECT COUNT(*) AS c FROM user_book WHERE BookId = ?", (bid,)
                ).fetchone()["c"]
                if records:
                    return False, "This book has circulation records and cannot be deleted."
                conn.execute("DELETE FROM book WHERE BookId = ?", (bid,))
        except DatabaseError as exc:
            return False, str(exc)
        log_operation("delete_book", auth_service.actor_id(), f"deleted book {bid} ({count} record(s))")
        return True, f"Book '{bid}' deleted ({count} record(s) removed)."

    def get_book_status(self, book_id):
        """Return detailed status: book records, active loans, waiting queue and ready reservations."""
        bid = (book_id or "").strip()
        rows = self.get_books_by_id(bid)
        if not rows:
            return None
        loans = db_manager.execute_query(
            "SELECT StudentId, BorrowTime FROM user_book WHERE BookId = ? AND BorrowState = 1 ORDER BY BorrowTime",
            (bid,),
        )
        for loan in loans:
            due = datetime.date.fromisoformat(str(loan["BorrowTime"])) + datetime.timedelta(days=LOAN_PERIOD_DAYS)
            loan["DueDate"] = due.isoformat()
        queue = db_manager.execute_query(
            "SELECT StudentId, BookingState AS QueueNumber, BorrowTime AS ReservedOn FROM user_book "
            "WHERE BookId = ? AND BorrowState = 0 AND ReturnTime IS NULL AND BookingState > 0 "
            "ORDER BY BookingState",
            (bid,),
        )
        ready = db_manager.execute_query(
            "SELECT StudentId, BorrowTime AS ReservedOn FROM user_book "
            "WHERE BookId = ? AND BorrowState = 0 AND ReturnTime IS NULL AND BookingState = 0",
            (bid,),
        )
        return {"rows": rows, "loans": loans, "queue": queue, "ready": ready}


book_service = BookService()
