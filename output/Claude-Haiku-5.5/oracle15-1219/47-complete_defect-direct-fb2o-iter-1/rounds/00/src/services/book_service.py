"""Book management: CRUD, search and inventory maintenance."""

from utils.database import db_manager, run_business_transaction, BusinessError
from utils.logger import log_operation
from utils.validators import validator, first_error, clean_text, parse_non_negative_int


def _escape_like(text):
    return text.replace("\\", "\\\\").replace("%", "\\%").replace("_", "\\_")


class BookService:
    def add_book(self, book_name, book_id, auth, category=None, publisher=None,
                 publish_time=None, num_storage=0):
        """Add a book with all 7 parameters. Returns (success, message)."""
        book_name = clean_text(book_name)
        book_id = clean_text(book_id)
        auth = clean_text(auth)
        category = clean_text(category) or None
        publisher = clean_text(publisher) or None
        publish_time = clean_text(publish_time) or None
        stock_raw = 0 if num_storage in (None, "") else num_storage
        stock = parse_non_negative_int(stock_raw)

        checks = [
            validator.validate_text(book_name, "Book title", 30),
            validator.validate_book_id(book_id),
            validator.validate_text(auth, "Author", 20),
            validator.validate_text(category, "Category", 10, required=False),
            validator.validate_text(publisher, "Publisher", 30, required=False),
            validator.validate_date(publish_time) if publish_time else (True, ""),
            (True, "") if stock is not None else (False, "Stock quantity must be a non-negative integer."),
        ]
        err = first_error(checks)
        if err:
            return False, err

        def work(conn):
            if conn.execute("SELECT 1 FROM book WHERE BookId = ?", (book_id,)).fetchone():
                raise BusinessError(f"Book ID {book_id} already exists.")
            conn.execute(
                "INSERT INTO book (BookName, BookId, Auth, Category, Publisher, PublishTime, "
                "NumStorage, NumCanBorrow, NumBookinged) VALUES (?, ?, ?, ?, ?, ?, ?, ?, 0)",
                (book_name, book_id, auth, category, publisher, publish_time, stock, stock),
            )
            return f"Book '{book_name}' added successfully (ID: {book_id}, stock: {stock})."

        ok, msg = run_business_transaction(work)
        if ok:
            log_operation("ADD_BOOK", None, f"book_id={book_id}")
        return ok, msg

    def get_book_by_id(self, book_id):
        rows = db_manager.execute_query("SELECT * FROM book WHERE BookId = ?", (clean_text(book_id),))
        return rows[0] if rows else None

    def get_all_books(self):
        return db_manager.execute_query("SELECT * FROM book ORDER BY BookName, BookId")

    def count_books(self):
        return db_manager.execute_query("SELECT COUNT(*) AS n FROM book")[0]["n"]

    def update_book(self, book_id, book_name=None, auth=None, category=None, publisher=None,
                    publish_time=None, num_storage=None):
        """Update book fields (None = unchanged). Stock changes keep the on-loan count consistent.
        Returns (success, message)."""
        book_id = clean_text(book_id)
        checks, assignments, params = [validator.validate_book_id(book_id)], [], []
        if book_name is not None:
            book_name = clean_text(book_name)
            checks.append(validator.validate_text(book_name, "Book title", 30))
            assignments.append("BookName = ?")
            params.append(book_name)
        if auth is not None:
            auth = clean_text(auth)
            checks.append(validator.validate_text(auth, "Author", 20))
            assignments.append("Auth = ?")
            params.append(auth)
        if category is not None:
            category = clean_text(category) or None
            checks.append(validator.validate_text(category, "Category", 10, required=False))
            assignments.append("Category = ?")
            params.append(category)
        if publisher is not None:
            publisher = clean_text(publisher) or None
            checks.append(validator.validate_text(publisher, "Publisher", 30, required=False))
            assignments.append("Publisher = ?")
            params.append(publisher)
        if publish_time is not None:
            publish_time = clean_text(publish_time) or None
            if publish_time:
                checks.append(validator.validate_date(publish_time))
            assignments.append("PublishTime = ?")
            params.append(publish_time)
        new_total = None
        if num_storage is not None:
            new_total = parse_non_negative_int(num_storage)
            checks.append((True, "") if new_total is not None
                          else (False, "Stock quantity must be a non-negative integer."))
        err = first_error(checks)
        if err:
            return False, err
        if not assignments and new_total is None:
            return False, "No changes were specified."

        def work(conn):
            book = conn.execute("SELECT * FROM book WHERE BookId = ?", (book_id,)).fetchone()
            if book is None:
                raise BusinessError(f"Book ID {book_id} does not exist.")
            local_assign = list(assignments)
            local_params = list(params)
            if new_total is not None:
                on_loan = book["NumStorage"] - book["NumCanBorrow"]
                if new_total < on_loan:
                    raise BusinessError(f"Stock cannot be lower than the {on_loan} copies currently on loan.")
                if new_total < book["NumBookinged"]:
                    raise BusinessError(f"Stock cannot be lower than the {book['NumBookinged']} pending reservations.")
                local_assign += ["NumStorage = ?", "NumCanBorrow = ?"]
                local_params += [new_total, new_total - on_loan]
            if local_assign:
                sql = (f"UPDATE book SET {', '.join(local_assign)}, UpdateTime = CURRENT_TIMESTAMP "
                       "WHERE BookId = ?")
                conn.execute(sql, (*local_params, book_id))
            title = conn.execute("SELECT BookName FROM book WHERE BookId = ?", (book_id,)).fetchone()["BookName"]
            return f"Book '{title}' (ID: {book_id}) updated successfully."

        ok, msg = run_business_transaction(work)
        if ok:
            log_operation("UPDATE_BOOK", None, f"book_id={book_id}")
        return ok, msg

    def delete_book(self, book_id):
        """Delete a book. Refused while copies are on loan. The menu must confirm first."""
        book_id = clean_text(book_id)
        err = validator.validate_book_id(book_id)[1]
        if err:
            return False, err

        def work(conn):
            book = conn.execute("SELECT BookName, NumStorage, NumCanBorrow FROM book WHERE BookId = ?",
                                (book_id,)).fetchone()
            if book is None:
                raise BusinessError(f"Book ID {book_id} does not exist.")
            on_loan = book["NumStorage"] - book["NumCanBorrow"]
            if on_loan > 0:
                raise BusinessError(f"Cannot delete: {on_loan} copy/copies are currently on loan.")
            conn.execute("DELETE FROM user_book WHERE BookId = ?", (book_id,))
            conn.execute("DELETE FROM book WHERE BookId = ?", (book_id,))
            return f"Book '{book['BookName']}' (ID: {book_id}) has been deleted."

        ok, msg = run_business_transaction(work)
        if ok:
            log_operation("DELETE_BOOK", None, f"book_id={book_id}")
        return ok, msg

    def search_books(self, title=None, author=None, category=None, book_id=None, publisher=None):
        """Multi-condition search. Title is a fuzzy match; other fields are exact matches."""
        conditions, params = [], []
        text = clean_text(title)
        if text:
            conditions.append("BookName LIKE ? ESCAPE '\\'")
            params.append(f"%{_escape_like(text)}%")
        for column, value in (("Auth", author), ("Category", category),
                              ("BookId", book_id), ("Publisher", publisher)):
            value = clean_text(value)
            if value:
                conditions.append(f"{column} = ?")
                params.append(value)
        sql = "SELECT * FROM book"
        if conditions:
            sql += " WHERE " + " AND ".join(conditions)
        sql += " ORDER BY BookName, BookId"
        return db_manager.execute_query(sql, params)


book_service = BookService()
