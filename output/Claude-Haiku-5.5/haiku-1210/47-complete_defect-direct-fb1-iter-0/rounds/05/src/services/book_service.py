"""Book information management: CRUD, search, inventory and status queries."""
from config.settings import LOW_STOCK_THRESHOLD
from services.auth_service import auth_service
from utils.database import DatabaseError, TransactionAbort, db_manager
from utils.logger import log_operation
from utils.validators import validator

BOOK_COLUMNS = ("BookName, BookId, Auth, Category, Publisher, PublishTime, "
                "NumStorage, NumCanBorrow, NumBookinged")

FIELD_COLUMNS = {
    "book_name": "BookName",
    "auth": "Auth",
    "category": "Category",
    "publisher": "Publisher",
    "publish_time": "PublishTime",
    "num_storage": "NumStorage",
}

SEARCH_COLUMNS = {
    "title": "BookName LIKE ? ESCAPE '\\'",
    "author": "Auth = ?",
    "category": "Category = ?",
    "book_id": "BookId = ?",
    "publisher": "Publisher = ?",
}


def _clean(value):
    if value is None:
        return None
    text = str(value).strip()
    return text if text else None


def _actor():
    return auth_service.current_student_id() or "system"


def _escape_like(text):
    return text.replace("\\", "\\\\").replace("%", "\\%").replace("_", "\\_")


class BookService:
    """Book CRUD and inventory operations. Admin checks are performed by the menus.

    Inventory model: NumStorage = copies currently on the shelf (available for loan),
    NumCanBorrow = copies available for loan (kept equal to NumStorage by borrow/return),
    NumBookinged = active reservations. Copies on loan are tracked in user_book.
    """

    def add_book(self, book_name, book_id, auth, category=None, publisher=None, publish_time=None, num_storage=0):
        book_name = _clean(book_name)
        book_id = _clean(book_id)
        auth = _clean(auth)
        category = _clean(category)
        publisher = _clean(publisher)
        publish_time = _clean(publish_time)
        stock_value = 0 if num_storage is None or str(num_storage).strip() == "" else num_storage
        checks = (
            validator.validate_book_title(book_name),
            validator.validate_book_id(book_id),
            validator.validate_author(auth),
            validator.validate_category(category),
            validator.validate_publisher(publisher),
            validator.validate_optional_date(publish_time),
            validator.validate_non_negative_int(stock_value, "Stock quantity"),
        )
        for ok, error in checks:
            if not ok:
                return False, error
        stock = int(str(stock_value).strip())
        try:
            with db_manager.transaction() as conn:
                if db_manager.query_tx(conn, "SELECT BookId FROM book WHERE BookId = ?", (book_id,)):
                    raise TransactionAbort("A book with this ID already exists.")
                db_manager.update_tx(
                    conn,
                    "INSERT INTO book (BookName, BookId, Auth, Category, Publisher, PublishTime, "
                    "NumStorage, NumCanBorrow, NumBookinged) VALUES (?, ?, ?, ?, ?, ?, ?, ?, 0)",
                    (book_name, book_id, auth, category, publisher, publish_time, stock, stock),
                )
        except TransactionAbort as exc:
            return False, str(exc)
        except DatabaseError:
            return False, "Adding the book failed because of a database error."
        log_operation("BOOK_ADD", _actor(), f"Added book {book_id} '{book_name}' with stock {stock}")
        return True, f"Book '{book_name}' (ID: {book_id}) added successfully with {stock} copies."

    def get_book_by_id(self, book_id):
        book_id = _clean(book_id)
        if not book_id:
            return None
        rows = db_manager.execute_query(f"SELECT {BOOK_COLUMNS} FROM book WHERE BookId = ?", (book_id,))
        return rows[0] if rows else None

    def get_all_books(self):
        return db_manager.execute_query(f"SELECT {BOOK_COLUMNS} FROM book ORDER BY BookId")

    def get_book_count(self):
        rows = db_manager.execute_query("SELECT COUNT(*) AS cnt FROM book")
        return int(rows[0]["cnt"]) if rows else 0

    def update_book(self, book_id, **changes):
        """Update book fields. Accepted keys: book_name, auth, category, publisher, publish_time, num_storage.

        num_storage changes the on-shelf stock; the available count moves by the same delta.
        """
        book_id = _clean(book_id)
        if not book_id:
            return False, "Book ID is required."
        unknown = [key for key in changes if key not in FIELD_COLUMNS]
        if unknown:
            return False, f"Unknown field(s): {', '.join(unknown)}."
        cleaned = {}
        for key, value in changes.items():
            if key == "num_storage":
                ok, error = validator.validate_non_negative_int(value, "Stock quantity")
                if not ok:
                    return False, error
                cleaned[key] = int(str(value).strip())
                continue
            value = _clean(value)
            validate = {
                "book_name": validator.validate_book_title,
                "auth": validator.validate_author,
                "category": validator.validate_category,
                "publisher": validator.validate_publisher,
                "publish_time": validator.validate_optional_date,
            }[key]
            ok, error = validate(value)
            if not ok:
                return False, error
            cleaned[key] = value
        if not cleaned:
            return False, "No changes were provided."
        try:
            with db_manager.transaction() as conn:
                rows = db_manager.query_tx(conn, "SELECT * FROM book WHERE BookId = ?", (book_id,))
                if not rows:
                    raise TransactionAbort("Book not found.")
                book = rows[0]
                assignments = []
                params = []
                if "num_storage" in cleaned:
                    new_stock = cleaned.pop("num_storage")
                    delta = new_stock - int(book["NumStorage"])
                    if int(book["NumCanBorrow"]) + delta < 0:
                        raise TransactionAbort("Stock cannot be reduced below zero available copies.")
                    assignments += ["NumStorage = ?", "NumCanBorrow = NumCanBorrow + ?"]
                    params += [new_stock, delta]
                for key, value in cleaned.items():
                    assignments.append(f"{FIELD_COLUMNS[key]} = ?")
                    params.append(value)
                db_manager.update_tx(
                    conn,
                    f"UPDATE book SET {', '.join(assignments)}, UpdateTime = CURRENT_TIMESTAMP WHERE BookId = ?",
                    tuple(params) + (book_id,),
                )
        except TransactionAbort as exc:
            return False, str(exc)
        except DatabaseError:
            return False, "Update failed because of a database error."
        log_operation("BOOK_UPDATE", _actor(), f"Updated book {book_id}: {', '.join(changes.keys())}")
        return True, f"Book {book_id} updated successfully."

    def delete_book(self, book_id):
        """Delete a book and its circulation history. Refused while copies are on loan or reserved."""
        book_id = _clean(book_id)
        if not book_id:
            return False, "Book ID is required."
        try:
            with db_manager.transaction() as conn:
                if not db_manager.query_tx(conn, "SELECT BookId FROM book WHERE BookId = ?", (book_id,)):
                    raise TransactionAbort("Book not found.")
                active = db_manager.query_tx(
                    conn,
                    "SELECT COUNT(*) AS cnt FROM user_book WHERE BookId = ? AND (BorrowState = 1 OR BookingState > 0)",
                    (book_id,),
                )
                if active and active[0]["cnt"]:
                    raise TransactionAbort("This book has active loans or reservations and cannot be deleted.")
                db_manager.update_tx(conn, "DELETE FROM user_book WHERE BookId = ?", (book_id,))
                db_manager.update_tx(conn, "DELETE FROM book WHERE BookId = ?", (book_id,))
        except TransactionAbort as exc:
            return False, str(exc)
        except DatabaseError:
            return False, "Deletion failed because of a database error."
        log_operation("BOOK_DELETE", _actor(), f"Deleted book {book_id}")
        return True, f"Book {book_id} was deleted."

    def search_books(self, criteria, value):
        """Search books. criteria: title (fuzzy), author, category, book_id, publisher (exact)."""
        criteria = (criteria or "").strip().lower()
        if criteria not in SEARCH_COLUMNS:
            return []
        ok, _error = validator.validate_search_text(value)
        if not ok:
            return []
        keyword = str(value).strip()
        if criteria == "title":
            keyword = f"%{_escape_like(keyword)}%"
        return db_manager.execute_query(
            f"SELECT {BOOK_COLUMNS} FROM book WHERE {SEARCH_COLUMNS[criteria]} ORDER BY BookName",
            (keyword,),
        )

    def get_low_stock_books(self, threshold=LOW_STOCK_THRESHOLD):
        return db_manager.execute_query(
            "SELECT BookName, BookId, NumStorage FROM book WHERE NumStorage < ? ORDER BY NumStorage, BookName",
            (threshold,),
        )

    def get_book_status(self, book_id):
        """Return book details with active loans and reservation queue, or None if not found."""
        book = self.get_book_by_id(book_id)
        if book is None:
            return None
        loans = db_manager.execute_query(
            "SELECT u.StudentId, s.Name, u.BorrowTime FROM user_book u "
            "JOIN user s ON s.StudentId = u.StudentId "
            "WHERE u.BookId = ? AND u.BorrowState = 1 ORDER BY u.BorrowTime",
            (book["BookId"],),
        )
        reservations = db_manager.execute_query(
            "SELECT u.StudentId, s.Name, u.BookingState FROM user_book u "
            "JOIN user s ON s.StudentId = u.StudentId "
            "WHERE u.BookId = ? AND u.BookingState > 0 ORDER BY u.BookingState",
            (book["BookId"],),
        )
        return {"book": book, "loans": loans, "reservations": reservations}


book_service = BookService()
