"""Book information management: CRUD, search, inventory and status queries."""
from services.auth_service import auth_service
from services.borrow_service import loan_due_info
from utils.database import db_manager, tx_exec, tx_one
from utils.errors import BusinessError, DatabaseError
from utils.logger import log_error, log_operation
from utils.validators import validator

UPDATABLE_FIELDS = {
    "book_name": "BookName",
    "auth": "Auth",
    "category": "Category",
    "publisher": "Publisher",
    "publish_time": "PublishTime",
    "num_storage": "NumStorage",
}


def _clean(value):
    if value is None:
        return None
    text = str(value).strip()
    return text if text else None


def _escape_like(text):
    return text.replace("\\", "\\\\").replace("%", "\\%").replace("_", "\\_")


def _actor():
    user = auth_service.current_user
    return user["StudentId"] if user else "system"


class BookService:
    def add_book(self, book_name, book_id, auth, category=None, publisher=None,
                 publish_time=None, num_storage=0):
        """Add a book with all 7 information items. Returns (success, message)."""
        name = _clean(book_name) or ""
        bid = _clean(book_id) or ""
        author = _clean(auth) or ""
        cat = _clean(category)
        pub = _clean(publisher)
        ptime = _clean(publish_time)
        stock_text = "0" if num_storage is None or str(num_storage).strip() == "" else str(num_storage).strip()

        checks = [
            validator.validate_book_name(name),
            validator.validate_book_id(bid),
            validator.validate_author(author),
            validator.validate_category(cat),
            validator.validate_publisher(pub),
            validator.validate_stock(stock_text),
        ]
        if ptime is not None:
            checks.append(validator.validate_date(ptime))
        for ok, error in checks:
            if not ok:
                return False, error
        stock = int(stock_text)

        try:
            with db_manager.transaction() as conn:
                if tx_one(conn, "SELECT BookId FROM book WHERE BookId = ?", (bid,)):
                    raise BusinessError("A book with this ID already exists.")
                tx_exec(conn,
                        "INSERT INTO book (BookName, BookId, Auth, Category, Publisher, PublishTime, "
                        "NumStorage, NumCanBorrow, NumBookinged) VALUES (?, ?, ?, ?, ?, ?, ?, ?, 0)",
                        (name, bid, author, cat, pub, ptime, stock, stock))
            log_operation("BOOK_ADD", _actor(), f"added book {bid} '{name}' (stock {stock})")
            return True, f"Book '{name}' ({bid}) added successfully with {stock} copies."
        except BusinessError as exc:
            return False, str(exc)
        except DatabaseError:
            return False, "Adding the book failed because of a database error."

    def get_book_by_id(self, book_id):
        """Return the unique book with this ID, or None."""
        bid = _clean(book_id)
        if not bid:
            return None
        try:
            rows = db_manager.execute_query("SELECT * FROM book WHERE BookId = ?", (bid,))
        except DatabaseError:
            return None
        return rows[0] if rows else None

    def get_all_books(self):
        try:
            return db_manager.execute_query("SELECT * FROM book ORDER BY BookId")
        except DatabaseError:
            return []

    def search_books(self, title=None, author=None, category=None, book_id=None, publisher=None):
        """Multi-condition search (all given conditions are combined with AND).

        title: fuzzy (partial, case-insensitive) match; the others are exact matches.
        """
        clauses, params = [], []
        title = _clean(title)
        author = _clean(author)
        category = _clean(category)
        book_id = _clean(book_id)
        publisher = _clean(publisher)
        if title:
            clauses.append("BookName LIKE ? ESCAPE '\\'")
            params.append(f"%{_escape_like(title)}%")
        if author:
            clauses.append("Auth = ?")
            params.append(author)
        if category:
            clauses.append("Category = ?")
            params.append(category)
        if book_id:
            clauses.append("BookId = ?")
            params.append(book_id)
        if publisher:
            clauses.append("Publisher = ?")
            params.append(publisher)
        if not clauses:
            return self.get_all_books()
        sql = "SELECT * FROM book WHERE " + " AND ".join(clauses) + " ORDER BY BookId"
        try:
            return db_manager.execute_query(sql, tuple(params))
        except DatabaseError:
            return []

    def update_book(self, book_id, **fields):
        """Update selected fields of a book. Returns (success, message).

        Supported keyword fields: book_name, auth, category, publisher,
        publish_time, num_storage.
        """
        bid = _clean(book_id) or ""
        if not fields:
            return False, "No changes were provided."
        unknown = [key for key in fields if key not in UPDATABLE_FIELDS]
        if unknown:
            return False, f"Unsupported field(s): {', '.join(unknown)}."

        values = {}
        for key, raw in fields.items():
            text = _clean(raw)
            if key == "book_name":
                ok, error = validator.validate_book_name(text or "")
            elif key == "auth":
                ok, error = validator.validate_author(text or "")
            elif key == "category":
                ok, error = validator.validate_category(text)
            elif key == "publisher":
                ok, error = validator.validate_publisher(text)
            elif key == "publish_time":
                ok, error = (validator.validate_date(text) if text is not None else (True, ""))
            else:  # num_storage
                ok, error = validator.validate_stock(text or "")
                if ok:
                    text = int(text)
            if not ok:
                return False, error
            values[key] = text

        try:
            with db_manager.transaction() as conn:
                book = tx_one(conn, "SELECT * FROM book WHERE BookId = ?", (bid,))
                if book is None:
                    raise BusinessError("Book not found.")
                assignments, params = [], []
                for key, value in values.items():
                    if key == "num_storage":
                        borrowed = int(book["NumStorage"]) - int(book["NumCanBorrow"])
                        if value < borrowed:
                            raise BusinessError(f"Stock cannot be lower than the {borrowed} copy(ies) "
                                                "currently on loan.")
                        if value < int(book["NumBookinged"]):
                            raise BusinessError(f"Stock cannot be lower than the {book['NumBookinged']} "
                                                "reservation(s) in the queue.")
                        assignments += ["NumStorage = ?", "NumCanBorrow = ?"]
                        params += [value, value - borrowed]
                    else:
                        assignments.append(f"{UPDATABLE_FIELDS[key]} = ?")
                        params.append(value)
                tx_exec(conn,
                        "UPDATE book SET " + ", ".join(assignments)
                        + ", UpdateTime = CURRENT_TIMESTAMP WHERE BookId = ?",
                        tuple(params) + (bid,))
            log_operation("BOOK_UPDATE", _actor(), f"updated book {bid}: {', '.join(values)}")
            return True, f"Book {bid} information updated successfully."
        except BusinessError as exc:
            return False, str(exc)
        except DatabaseError:
            return False, "Update failed because of a database error."

    def delete_book(self, book_id):
        """Delete a book that has no circulation records. Returns (success, message).

        The menu asks for confirmation before calling this method.
        """
        bid = _clean(book_id) or ""
        try:
            with db_manager.transaction() as conn:
                book = tx_one(conn, "SELECT BookName FROM book WHERE BookId = ?", (bid,))
                if book is None:
                    raise BusinessError("Book not found.")
                records = tx_one(conn, "SELECT COUNT(*) AS c FROM user_book WHERE BookId = ?", (bid,))["c"]
                if records:
                    raise BusinessError("This book has circulation records and cannot be deleted.")
                tx_exec(conn, "DELETE FROM book WHERE BookId = ?", (bid,))
            log_operation("BOOK_DELETE", _actor(), f"deleted book {bid} '{book['BookName']}'")
            return True, f"Book {bid} deleted successfully."
        except BusinessError as exc:
            return False, str(exc)
        except DatabaseError:
            return False, "Deletion failed because of a database error."

    def get_book_status(self, book_id):
        """Return book details with current borrowers and reservation queue, or None."""
        bid = _clean(book_id)
        if not bid:
            return None
        book = self.get_book_by_id(bid)
        if book is None:
            return None
        try:
            borrowers = db_manager.execute_query(
                "SELECT StudentId, BorrowTime FROM user_book WHERE BookId = ? AND BorrowState = 1 "
                "ORDER BY BorrowTime", (bid,))
            for row in borrowers:
                row["DueDate"], row["Status"] = loan_due_info(row["BorrowTime"])
            reservations = db_manager.execute_query(
                "SELECT BookingState AS QueueNumber, StudentId, BorrowTime AS RequestTime FROM user_book "
                "WHERE BookId = ? AND BorrowState = 0 AND BookingState > 0 ORDER BY BookingState", (bid,))
        except DatabaseError as exc:
            log_error("BOOK_STATUS", str(exc))
            return None
        return {"book": book, "borrowers": borrowers, "reservations": reservations}


book_service = BookService()
