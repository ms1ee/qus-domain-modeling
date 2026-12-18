"""Book catalogue service: CRUD, multi-condition search and inventory fields."""

from typing import Optional, Tuple

from services.common import actor_id, clean, first_error, to_int
from utils.database import DatabaseError, TransactionAbort, db_manager
from utils.logger import log_operation
from utils.validators import validator


def _escape_like(text: str) -> str:
    return text.replace("\\", "\\\\").replace("%", "\\%").replace("_", "\\_")


class BookService:
    """Book CRUD and search. Inventory: NumStorage = total copies, NumCanBorrow = available copies."""

    def add_book(self, book_name, book_id, auth, category=None, publisher=None,
                 publish_time=None, num_storage=0) -> Tuple[bool, str]:
        book_name = clean(book_name)
        book_id = clean(book_id)
        auth = clean(auth)
        category = clean(category) or None
        publisher = clean(publisher) or None
        publish_time = clean(publish_time) or None
        if num_storage is None or (isinstance(num_storage, str) and num_storage.strip() == ""):
            num_storage = 0
        error = first_error(
            validator.validate_book_name(book_name),
            validator.validate_book_id(book_id),
            validator.validate_author(auth),
            validator.validate_category(category),
            validator.validate_publisher(publisher),
            validator.validate_optional_date(publish_time),
            validator.validate_stock(num_storage),
        )
        if error:
            return False, error
        stock = to_int(num_storage)
        try:
            with db_manager.transaction() as conn:
                if db_manager.query_on(conn, "SELECT 1 FROM book WHERE BookId = ?", (book_id,)):
                    raise TransactionAbort(f"Book ID '{book_id}' already exists.")
                db_manager.update_on(
                    conn,
                    """INSERT INTO book (BookName, BookId, Auth, Category, Publisher, PublishTime,
                                         NumStorage, NumCanBorrow, NumBookinged)
                       VALUES (?, ?, ?, ?, ?, ?, ?, ?, 0)""",
                    (book_name, book_id, auth, category, publisher, publish_time, stock, stock),
                )
        except (TransactionAbort, DatabaseError) as exc:
            return False, str(exc)
        log_operation("BOOK_ADD", actor_id(), f"Added book {book_id} '{book_name}' x{stock}")
        return True, f"Book '{book_name}' (ID: {book_id}) added successfully with {stock} copies."

    def get_book_by_id(self, book_id) -> Optional[dict]:
        rows = db_manager.execute_query("SELECT * FROM book WHERE BookId = ?", (clean(book_id),))
        return rows[0] if rows else None

    def get_all_books(self) -> list:
        return db_manager.execute_query("SELECT * FROM book ORDER BY BookId")

    def search_books(self, title=None, author=None, category=None, book_id=None, publisher=None) -> list:
        """Multi-condition search. Title is a fuzzy match; other fields are exact matches."""
        clauses, params = [], []
        title = clean(title)
        if title:
            clauses.append("BookName LIKE ? ESCAPE '\\'")
            params.append(f"%{_escape_like(title)}%")
        for column, value in (("Auth", author), ("Category", category),
                              ("BookId", book_id), ("Publisher", publisher)):
            value = clean(value)
            if value:
                clauses.append(f"{column} = ?")
                params.append(value)
        if not clauses:
            return self.get_all_books()
        sql = "SELECT * FROM book WHERE " + " AND ".join(clauses) + " ORDER BY BookName"
        return db_manager.execute_query(sql, params)

    def update_book(self, book_id, book_name=None, auth=None, category=None, publisher=None,
                    publish_time=None, num_storage=None) -> Tuple[bool, str]:
        """Update selected fields. Parameters left as None are not changed."""
        book_id = clean(book_id)
        try:
            with db_manager.transaction() as conn:
                rows = db_manager.query_on(conn, "SELECT * FROM book WHERE BookId = ?", (book_id,))
                if not rows:
                    raise TransactionAbort("Book not found.")
                old = rows[0]
                assignments, params = [], []

                def add_field(column, value, validate, optional=False):
                    nonlocal assignments, params
                    value = clean(value)
                    if optional and value == "":
                        value = None
                    ok, err = validate(value)
                    if not ok:
                        raise TransactionAbort(err)
                    assignments.append(f"{column} = ?")
                    params.append(value)

                if book_name is not None:
                    add_field("BookName", book_name, validator.validate_book_name)
                if auth is not None:
                    add_field("Auth", auth, validator.validate_author)
                if category is not None:
                    add_field("Category", category, validator.validate_category, optional=True)
                if publisher is not None:
                    add_field("Publisher", publisher, validator.validate_publisher, optional=True)
                if publish_time is not None:
                    add_field("PublishTime", publish_time, validator.validate_optional_date, optional=True)
                if num_storage is not None:
                    ok, err = validator.validate_stock(num_storage)
                    if not ok:
                        raise TransactionAbort(err)
                    new_total = to_int(num_storage)
                    on_loan = old["NumStorage"] - old["NumCanBorrow"]
                    if new_total < on_loan:
                        raise TransactionAbort(
                            f"Stock cannot be lower than the {on_loan} copies currently on loan."
                        )
                    if new_total < old["NumBookinged"]:
                        raise TransactionAbort(
                            f"Stock cannot be lower than the {old['NumBookinged']} pending reservations."
                        )
                    assignments += ["NumStorage = ?", "NumCanBorrow = ?"]
                    params += [new_total, new_total - on_loan]
                if not assignments:
                    raise TransactionAbort("No changes were provided.")
                assignments.append("UpdateTime = CURRENT_TIMESTAMP")
                db_manager.update_on(
                    conn,
                    f"UPDATE book SET {', '.join(assignments)} WHERE BookId = ?",
                    tuple(params + [book_id]),
                )
        except (TransactionAbort, DatabaseError) as exc:
            return False, str(exc)
        log_operation("BOOK_UPDATE", actor_id(), f"Updated book {book_id}")
        return True, f"Book '{book_id}' updated successfully."

    def delete_book(self, book_id) -> Tuple[bool, str]:
        """Delete a book. Only books with no circulation records can be deleted."""
        book_id = clean(book_id)
        name = ""
        try:
            with db_manager.transaction() as conn:
                rows = db_manager.query_on(conn, "SELECT BookName FROM book WHERE BookId = ?", (book_id,))
                if not rows:
                    raise TransactionAbort(f"Book '{book_id}' not found.")
                name = rows[0]["BookName"]
                loans = db_manager.query_on(
                    conn, "SELECT COUNT(*) AS cnt FROM user_book WHERE BookId = ?", (book_id,)
                )[0]["cnt"]
                history = db_manager.query_on(
                    conn, "SELECT COUNT(*) AS cnt FROM borrow_history WHERE BookId = ?", (book_id,)
                )[0]["cnt"]
                if loans or history:
                    raise TransactionAbort("Cannot delete this book: it has circulation records.")
                db_manager.update_on(conn, "DELETE FROM book WHERE BookId = ?", (book_id,))
        except (TransactionAbort, DatabaseError) as exc:
            return False, str(exc)
        log_operation("BOOK_DELETE", actor_id(), f"Deleted book {book_id}")
        return True, f"Book '{name}' (ID: {book_id}) deleted successfully."


book_service = BookService()
