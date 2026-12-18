"""Book management service: CRUD, multi-condition search and status queries."""
from models.book import Book
from services.auth_service import current_actor_id
from utils.database import db_manager, db_safe, fetch_one
from utils.logger import log_operation
from utils.validators import clean_text, validator

UPDATABLE_FIELDS = ("book_name", "auth", "category", "publisher", "publish_time", "num_storage")


def _validate_field(key, text):
    if key == "book_name":
        return validator.validate_book_title(text)
    if key == "auth":
        return validator.validate_author(text)
    if key == "category":
        return validator.validate_category(text)
    if key == "publisher":
        return validator.validate_publisher(text)
    if key == "publish_time":
        return validator.validate_optional_date(text)
    if key == "num_storage":
        return validator.validate_stock(text)
    return False, "Unknown field."


def _escape_like(text):
    return text.replace("\\", "\\\\").replace("%", "\\%").replace("_", "\\_")


class BookService:
    @db_safe((False, "Adding the book failed because of a database error."))
    def add_book(self, book_name, book_id, auth, category=None, publisher=None,
                 publish_time=None, num_storage=0):
        book_name = clean_text(book_name)
        book_id = clean_text(book_id)
        auth = clean_text(auth)
        category = clean_text(category) or None
        publisher = clean_text(publisher) or None
        publish_time = clean_text(publish_time) or None
        stock_text = clean_text(num_storage) or "0"
        checks = [
            validator.validate_book_title(book_name),
            validator.validate_book_id(book_id),
            validator.validate_author(auth),
            validator.validate_category(category),
            validator.validate_publisher(publisher),
            validator.validate_optional_date(publish_time),
            validator.validate_stock(stock_text),
        ]
        for valid, error in checks:
            if not valid:
                return False, error
        stock = int(stock_text)
        with db_manager.transaction() as conn:
            if fetch_one(conn, "SELECT BookId FROM book WHERE BookId = ?", (book_id,)) is not None:
                return False, f"A book with ID '{book_id}' already exists."
            conn.execute(
                "INSERT INTO book (BookName, BookId, Auth, Category, Publisher, PublishTime, "
                "NumStorage, NumCanBorrow, NumBookinged) VALUES (?, ?, ?, ?, ?, ?, ?, ?, 0)",
                (book_name, book_id, auth, category, publisher, publish_time, stock, stock),
            )
        log_operation("add_book", current_actor_id(), f"added book {book_id} '{book_name}' stock={stock}")
        return True, f"Book '{book_name}' (ID: {book_id}) added successfully with stock {stock}."

    @db_safe(None)
    def get_book_by_id(self, book_id):
        rows = db_manager.execute_query("SELECT * FROM book WHERE BookId = ?", (clean_text(book_id),))
        return Book.from_row(rows[0]) if rows else None

    @db_safe(None)
    def get_all_books(self):
        rows = db_manager.execute_query("SELECT * FROM book ORDER BY BookName, BookId")
        return [Book.from_row(row) for row in rows]

    @db_safe(None)
    def search_books(self, title=None, author=None, category=None, book_id=None, publisher=None):
        """Search with any combination of conditions (combined with AND).

        title: fuzzy (partial, case-insensitive) match; others are exact matches.
        """
        clauses, params = [], []
        if clean_text(title):
            clauses.append("BookName LIKE ? ESCAPE '\\'")
            params.append(f"%{_escape_like(clean_text(title))}%")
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
        rows = db_manager.execute_query(sql, params)
        return [Book.from_row(row) for row in rows]

    @db_safe((False, "Update failed because of a database error."))
    def update_book(self, book_id, **fields):
        """Update one or more fields. Supported keys: book_name, auth, category, publisher,
        publish_time, num_storage. Empty optional text clears the field."""
        book_id = clean_text(book_id)
        unknown = [key for key in fields if key not in UPDATABLE_FIELDS]
        if unknown:
            return False, f"Unsupported field(s): {', '.join(unknown)}."
        with db_manager.transaction() as conn:
            row = fetch_one(conn, "SELECT * FROM book WHERE BookId = ?", (book_id,))
            if row is None:
                return False, "Book not found."
            book = Book.from_row(row)
            values = {
                "book_name": book.book_name,
                "auth": book.auth,
                "category": book.category,
                "publisher": book.publisher,
                "publish_time": book.publish_time,
            }
            for key, value in fields.items():
                text = clean_text(value)
                valid, error = _validate_field(key, text)
                if not valid:
                    return False, error
                if key != "num_storage":
                    values[key] = text or None
            new_storage = book.num_storage
            new_available = book.num_can_borrow
            if "num_storage" in fields:
                new_storage = int(clean_text(fields["num_storage"]))
                on_loan = book.num_storage - book.num_can_borrow
                if new_storage < on_loan:
                    return False, f"Stock cannot be lower than the {on_loan} copies currently on loan."
                if new_storage < book.num_bookinged:
                    return False, f"Stock cannot be lower than the {book.num_bookinged} active reservations."
                new_available = new_storage - on_loan
            conn.execute(
                "UPDATE book SET BookName = ?, Auth = ?, Category = ?, Publisher = ?, PublishTime = ?, "
                "NumStorage = ?, NumCanBorrow = ?, UpdateTime = CURRENT_TIMESTAMP WHERE BookId = ?",
                (values["book_name"], values["auth"], values["category"], values["publisher"],
                 values["publish_time"], new_storage, new_available, book_id),
            )
        log_operation("update_book", current_actor_id(), f"updated book {book_id}: {sorted(fields)}")
        return True, f"Book (ID: {book_id}) updated successfully."

    @db_safe((False, "Deletion failed because of a database error."))
    def delete_book(self, book_id):
        """Delete a book. Only books without any circulation records can be deleted."""
        book_id = clean_text(book_id)
        with db_manager.transaction() as conn:
            row = fetch_one(conn, "SELECT BookName FROM book WHERE BookId = ?", (book_id,))
            if row is None:
                return False, "Book not found."
            count = int(fetch_one(conn, "SELECT COUNT(*) AS c FROM user_book WHERE BookId = ?",
                                  (book_id,))["c"])
            if count > 0:
                return False, "This book has circulation records and cannot be deleted."
            conn.execute("DELETE FROM book WHERE BookId = ?", (book_id,))
        log_operation("delete_book", current_actor_id(), f"deleted book {book_id}")
        return True, f"Book '{row['BookName']}' (ID: {book_id}) has been deleted."

    @db_safe(None)
    def get_book_status(self, book_id):
        """Return book details with current loans, reservation queue and total borrow count."""
        book = self.get_book_by_id(book_id)
        if book is None:
            return None
        loans = db_manager.execute_query(
            "SELECT ub.*, u.Name FROM user_book ub JOIN user u ON u.StudentId = ub.StudentId "
            "WHERE ub.BookId = ? AND ub.BorrowState = 1 AND ub.BookingState = 0 ORDER BY ub.BorrowTime",
            (book.book_id,),
        )
        reservations = db_manager.execute_query(
            "SELECT ub.*, u.Name FROM user_book ub JOIN user u ON u.StudentId = ub.StudentId "
            "WHERE ub.BookId = ? AND ub.BorrowState = 0 AND ub.BookingState > 0 ORDER BY ub.BookingState",
            (book.book_id,),
        )
        total = db_manager.execute_query(
            "SELECT COUNT(*) AS c FROM user_book WHERE BookId = ? AND BookingState = 0",
            (book.book_id,),
        )[0]["c"]
        return {"book": book, "active_loans": loans, "reservations": reservations, "total_borrows": total}


book_service = BookService()
