"""Book information management service."""
import sqlite3

from services.auth_service import auth_service
from utils.database import db_manager, query_in
from utils.logger import log_error, log_operation
from utils.validators import validator

OPTIONAL_FIELDS = {"category", "publisher", "publish_time"}
COLUMN_MAP = {
    "book_name": "BookName",
    "author": "Auth",
    "category": "Category",
    "publisher": "Publisher",
    "publish_time": "PublishTime",
}


class BookService:
    @staticmethod
    def _check_field(key, value):
        if key == "book_name":
            return validator.validate_book_title(value)
        if key == "author":
            return validator.validate_author(value)
        if key == "category":
            return validator.validate_category(value)
        if key == "publisher":
            return validator.validate_publisher(value)
        if key == "publish_time":
            return validator.validate_date(value, required=False)
        if key == "num_storage":
            return validator.validate_stock(value)
        return False, f"Unknown field: {key}"

    @staticmethod
    def _normalize(key, value):
        if key == "num_storage":
            return int(str(value).strip())
        if value is None:
            return None
        text = str(value).strip()
        if key in OPTIONAL_FIELDS and text == "":
            return None
        return text

    @staticmethod
    def _count(conn, sql, params=()):
        return int(query_in(conn, sql, params)[0]["c"])

    # ----- create ----------------------------------------------------------
    def add_book(self, book_name, book_id, auth, category=None, publisher=None,
                 publish_time=None, num_storage=0):
        if num_storage is None:
            num_storage = 0
        ok, err = validator.validate_book_id(book_id)
        if not ok:
            return False, err
        values = {
            "book_name": book_name,
            "author": auth,
            "category": category,
            "publisher": publisher,
            "publish_time": publish_time,
            "num_storage": num_storage,
        }
        for key, value in values.items():
            ok, err = self._check_field(key, value)
            if not ok:
                return False, err

        book_id = str(book_id).strip()
        stock = int(str(num_storage).strip())
        name = self._normalize("book_name", book_name)
        author = self._normalize("author", auth)
        cat = self._normalize("category", category)
        pub = self._normalize("publisher", publisher)
        pub_time = self._normalize("publish_time", publish_time)

        try:
            with db_manager.transaction() as conn:
                if query_in(conn, "SELECT 1 FROM book WHERE BookId = ?", (book_id,)):
                    return False, f"Book ID {book_id} already exists."
                conn.execute(
                    "INSERT INTO book (BookName, BookId, Auth, Category, Publisher, PublishTime, "
                    "NumStorage, NumCanBorrow, NumBookinged) VALUES (?, ?, ?, ?, ?, ?, ?, ?, 0)",
                    (name, book_id, author, cat, pub, pub_time, stock, stock),
                )
        except sqlite3.Error as exc:
            log_error("add_book", str(exc))
            return False, "Adding the book failed due to a database error."

        log_operation("add_book", auth_service.actor_id(), f"Added book {book_id} ({name})")
        return True, f"Book '{name}' (ID: {book_id}) added with {stock} copies."

    # ----- read ------------------------------------------------------------
    def get_book_by_id(self, book_id):
        if book_id is None:
            return None
        rows = db_manager.execute_query(
            "SELECT * FROM book WHERE BookId = ?", (str(book_id).strip(),)
        )
        return rows[0] if rows else None

    def get_all_books(self):
        return db_manager.execute_query("SELECT * FROM book ORDER BY BookName, BookId")

    def search_books(self, title=None, author=None, category=None, book_id=None, publisher=None):
        """Multi-condition search. Title is a fuzzy match; other fields are exact."""
        conditions, params = [], []
        if title:
            conditions.append("BookName LIKE ?")
            params.append(f"%{str(title).strip()}%")
        if author:
            conditions.append("Auth = ?")
            params.append(str(author).strip())
        if category:
            conditions.append("Category = ?")
            params.append(str(category).strip())
        if book_id:
            conditions.append("BookId = ?")
            params.append(str(book_id).strip())
        if publisher:
            conditions.append("Publisher = ?")
            params.append(str(publisher).strip())
        sql = "SELECT * FROM book"
        if conditions:
            sql += " WHERE " + " AND ".join(conditions)
        sql += " ORDER BY BookName, BookId"
        return db_manager.execute_query(sql, params)

    def search_by_title(self, keyword):
        return self.search_books(title=keyword)

    def search_by_author(self, author):
        return self.search_books(author=author)

    def search_by_category(self, category):
        return self.search_books(category=category)

    def search_by_book_id(self, book_id):
        book = self.get_book_by_id(book_id)
        return [book] if book else []

    def search_by_publisher(self, publisher):
        return self.search_books(publisher=publisher)

    def get_book_status(self, book_id):
        """Return book details with active loans and reservation queue, or None."""
        book = self.get_book_by_id(book_id)
        if book is None:
            return None
        loans = db_manager.execute_query(
            "SELECT ub.StudentId, u.Name, ub.BorrowTime FROM user_book ub "
            "LEFT JOIN user u ON u.StudentId = ub.StudentId "
            "WHERE ub.BookId = ? AND ub.BorrowState = 1 ORDER BY ub.BorrowTime, ub.LoanId",
            (book["BookId"],),
        )
        reservations = db_manager.execute_query(
            "SELECT ub.StudentId, u.Name, ub.BookingState AS QueueNumber FROM user_book ub "
            "LEFT JOIN user u ON u.StudentId = ub.StudentId "
            "WHERE ub.BookId = ? AND ub.BookingState > 0 ORDER BY ub.BookingState",
            (book["BookId"],),
        )
        return {"book": book, "active_loans": loans, "reservations": reservations}

    # ----- update ----------------------------------------------------------
    def update_book(self, book_id, **fields):
        """Update fields: book_name, author, category, publisher, publish_time, num_storage."""
        book_id = "" if book_id is None else str(book_id).strip()
        allowed = set(COLUMN_MAP) | {"num_storage"}
        if not fields or set(fields) - allowed:
            return False, "Unknown or empty update fields."

        for key, value in fields.items():
            if value is None or (key in OPTIONAL_FIELDS and str(value).strip() == ""):
                continue
            ok, err = self._check_field(key, value)
            if not ok:
                return False, err

        try:
            with db_manager.transaction() as conn:
                rows = query_in(conn, "SELECT * FROM book WHERE BookId = ?", (book_id,))
                if not rows:
                    return False, "Book not found."
                book = rows[0]

                assignments, params = [], []
                for key, column in COLUMN_MAP.items():
                    if key in fields and fields[key] is not None:
                        value = self._normalize(key, fields[key])
                        if value is None and key not in OPTIONAL_FIELDS:
                            continue
                        assignments.append(f"{column} = ?")
                        params.append(value)

                if fields.get("num_storage") is not None:
                    new_total = self._normalize("num_storage", fields["num_storage"])
                    reserved = int(book["NumBookinged"])
                    borrowed = int(book["NumStorage"]) - int(book["NumCanBorrow"])
                    if new_total < reserved:
                        return False, f"Stock cannot be lower than the {reserved} reservation(s)."
                    if new_total < borrowed:
                        return False, (f"Stock cannot be lower than the {borrowed} copy(ies) "
                                       f"currently on loan.")
                    assignments += ["NumStorage = ?", "NumCanBorrow = ?"]
                    params += [new_total, new_total - borrowed]

                if not assignments:
                    return False, "No changes were provided."

                assignments.append("UpdateTime = CURRENT_TIMESTAMP")
                params.append(book_id)
                conn.execute(
                    f"UPDATE book SET {', '.join(assignments)} WHERE BookId = ?", params
                )
        except sqlite3.Error as exc:
            log_error("update_book", str(exc))
            return False, "Update failed due to a database error."

        log_operation("update_book", auth_service.actor_id(), f"Modified book {book_id}")
        return True, f"Book {book_id} updated successfully."

    # ----- delete ----------------------------------------------------------
    def delete_book(self, book_id):
        book_id = "" if book_id is None else str(book_id).strip()
        try:
            with db_manager.transaction() as conn:
                if not query_in(conn, "SELECT 1 FROM book WHERE BookId = ?", (book_id,)):
                    return False, "Book not found."
                records = self._count(
                    conn, "SELECT COUNT(*) AS c FROM user_book WHERE BookId = ?", (book_id,)
                )
                if records:
                    return False, (f"Book {book_id} has {records} circulation record(s) "
                                   f"and cannot be deleted.")
                conn.execute("DELETE FROM book WHERE BookId = ?", (book_id,))
        except sqlite3.Error as exc:
            log_error("delete_book", str(exc))
            return False, "Deletion failed due to a database error."

        log_operation("delete_book", auth_service.actor_id(), f"Deleted book {book_id}")
        return True, f"Book {book_id} deleted."


book_service = BookService()
