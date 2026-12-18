"""Book inventory management service."""
from services.auth_service import auth_service
from services.borrow_service import due_date_for
from utils.database import DB_ERRORS, db_manager, fetch_all, fetch_one, scalar
from utils.logger import log_error, log_operation
from utils.validators import validator


def _clean(value):
    if value is None:
        return None
    text = str(value).strip()
    return text if text else None


class BookService:
    def get_book_by_id(self, book_id):
        bid = _clean(book_id)
        if bid is None:
            return None
        try:
            with db_manager.connection() as conn:
                return fetch_one(conn, "SELECT * FROM book WHERE BookId = ?", (bid,))
        except DB_ERRORS as exc:
            log_error("GET_BOOK", str(exc))
            return None

    def get_all_books(self):
        try:
            with db_manager.connection() as conn:
                return fetch_all(conn, "SELECT * FROM book ORDER BY BookName, BookId")
        except DB_ERRORS as exc:
            log_error("LIST_BOOKS", str(exc))
            return []

    def add_book(self, book_name, book_id, auth, category=None, publisher=None,
                 publish_time=None, num_storage=0):
        name = _clean(book_name) or ""
        bid = _clean(book_id) or ""
        author = _clean(auth) or ""
        cat = _clean(category)
        pub = _clean(publisher)
        when = _clean(publish_time)

        ok, err = validator.validate_book_name(name)
        if not ok:
            return False, err
        ok, err = validator.validate_book_id(bid)
        if not ok:
            return False, err
        ok, err = validator.validate_author(author)
        if not ok:
            return False, err
        if cat is not None:
            ok, err = validator.validate_category(cat)
            if not ok:
                return False, err
        if pub is not None:
            ok, err = validator.validate_publisher(pub)
            if not ok:
                return False, err
        if when is not None:
            ok, err = validator.validate_date(when)
            if not ok:
                return False, err

        stock_text = "0" if num_storage is None or str(num_storage).strip() == "" else str(num_storage).strip()
        ok, err = validator.validate_non_negative_int(stock_text)
        if not ok:
            return False, err
        stock = int(stock_text)

        try:
            if self.get_book_by_id(bid) is not None:
                return False, f"Book ID '{bid}' already exists."
            db_manager.execute_update(
                "INSERT INTO book (BookName, BookId, Auth, Category, Publisher, PublishTime, "
                "NumStorage, NumCanBorrow, NumBookinged) VALUES (?, ?, ?, ?, ?, ?, ?, ?, 0)",
                (name, bid, author, cat, pub, when, stock, stock),
            )
        except DB_ERRORS:
            return False, "Failed to add the book due to a database error."
        log_operation("ADD_BOOK", auth_service.current_student_id(), f"book={bid} title={name}")
        return True, f"Book '{name}' added successfully (ID: {bid}, stock: {stock})."

    def search_books(self, book_name=None, auth=None, category=None, book_id=None, publisher=None):
        """Multi-condition search. Title is a fuzzy match; other fields are exact matches."""
        clauses = []
        params = []
        keyword = _clean(book_name)
        if keyword:
            escaped = keyword.replace("\\", "\\\\").replace("%", "\\%").replace("_", "\\_")
            clauses.append("BookName LIKE ? ESCAPE '\\'")
            params.append(f"%{escaped}%")
        for column, value in (("Auth", auth), ("Category", category),
                              ("BookId", book_id), ("Publisher", publisher)):
            cleaned = _clean(value)
            if cleaned:
                clauses.append(f"{column} = ?")
                params.append(cleaned)
        sql = "SELECT * FROM book"
        if clauses:
            sql += " WHERE " + " AND ".join(clauses)
        sql += " ORDER BY BookName, BookId"
        try:
            with db_manager.connection() as conn:
                return fetch_all(conn, sql, params)
        except DB_ERRORS as exc:
            log_error("SEARCH_BOOKS", str(exc))
            return []

    def update_book(self, book_id, book_name=None, auth=None, category=None, publisher=None,
                    publish_time=None, num_storage=None):
        bid = _clean(book_id) or ""
        try:
            with db_manager.transaction() as conn:
                book = fetch_one(conn, "SELECT * FROM book WHERE BookId = ?", (bid,))
                if book is None:
                    return False, "Book not found."
                updates = {}
                new_name = _clean(book_name)
                if new_name is not None:
                    ok, err = validator.validate_book_name(new_name)
                    if not ok:
                        return False, err
                    updates["BookName"] = new_name
                new_author = _clean(auth)
                if new_author is not None:
                    ok, err = validator.validate_author(new_author)
                    if not ok:
                        return False, err
                    updates["Auth"] = new_author
                new_category = _clean(category)
                if new_category is not None:
                    ok, err = validator.validate_category(new_category)
                    if not ok:
                        return False, err
                    updates["Category"] = new_category
                new_publisher = _clean(publisher)
                if new_publisher is not None:
                    ok, err = validator.validate_publisher(new_publisher)
                    if not ok:
                        return False, err
                    updates["Publisher"] = new_publisher
                new_when = _clean(publish_time)
                if new_when is not None:
                    ok, err = validator.validate_date(new_when)
                    if not ok:
                        return False, err
                    updates["PublishTime"] = new_when

                stock_text = _clean(num_storage)
                if stock_text is not None:
                    ok, err = validator.validate_non_negative_int(stock_text)
                    if not ok:
                        return False, err
                    new_total = int(stock_text)
                    on_loan = int(book["NumStorage"]) - int(book["NumCanBorrow"])
                    new_available = new_total - on_loan
                    if new_available < 0:
                        return False, f"Total stock cannot be less than the {on_loan} copies currently on loan."
                    if new_total < int(book["NumBookinged"]):
                        return False, (f"Total stock cannot be less than the {book['NumBookinged']} "
                                       "reservations in the queue.")
                    updates["NumStorage"] = new_total
                    updates["NumCanBorrow"] = new_available

                if not updates:
                    return False, "No changes were provided."
                assignments = ", ".join(f"{column} = ?" for column in updates)
                conn.execute(
                    f"UPDATE book SET {assignments}, UpdateTime = CURRENT_TIMESTAMP WHERE BookId = ?",
                    list(updates.values()) + [bid],
                )
                title = updates.get("BookName", book["BookName"])
        except DB_ERRORS:
            return False, "Update failed due to a database error."
        log_operation("UPDATE_BOOK", auth_service.current_student_id(), f"book={bid}")
        return True, f"Book '{title}' (ID: {bid}) updated successfully."

    def delete_book(self, book_id):
        bid = _clean(book_id) or ""
        try:
            with db_manager.transaction() as conn:
                book = fetch_one(conn, "SELECT BookName FROM book WHERE BookId = ?", (bid,))
                if book is None:
                    return False, "Book not found."
                pending = scalar(
                    conn,
                    "SELECT COUNT(*) FROM user_book WHERE BookId = ? AND (BorrowState = 1 OR BookingState > 0)",
                    (bid,),
                )
                if pending:
                    return False, "This book has active loans or reservations and cannot be deleted."
                conn.execute("DELETE FROM user_book WHERE BookId = ?", (bid,))
                conn.execute("DELETE FROM book WHERE BookId = ?", (bid,))
        except DB_ERRORS:
            return False, "Deletion failed due to a database error."
        log_operation("DELETE_BOOK", auth_service.current_student_id(), f"book={bid}")
        return True, f"Book '{book['BookName']}' (ID: {bid}) has been deleted."

    def get_book_status(self, book_id):
        """Return book details with current loans and the reservation queue, or None."""
        bid = _clean(book_id)
        if bid is None:
            return None
        try:
            with db_manager.connection() as conn:
                book = fetch_one(conn, "SELECT * FROM book WHERE BookId = ?", (bid,))
                if book is None:
                    return None
                loans = fetch_all(
                    conn,
                    "SELECT ur.StudentId, u.Name, ur.BorrowTime FROM user_book ur "
                    "LEFT JOIN user u ON u.StudentId = ur.StudentId "
                    "WHERE ur.BookId = ? AND ur.BorrowState = 1 ORDER BY ur.BorrowTime",
                    (bid,),
                )
                reservations = fetch_all(
                    conn,
                    "SELECT ur.StudentId, u.Name, ur.BorrowTime, ur.BookingState FROM user_book ur "
                    "LEFT JOIN user u ON u.StudentId = ur.StudentId "
                    "WHERE ur.BookId = ? AND ur.BorrowState = 0 AND ur.ReturnTime IS NULL "
                    "AND ur.BookingState > 0 ORDER BY ur.BookingState",
                    (bid,),
                )
        except DB_ERRORS as exc:
            log_error("BOOK_STATUS", str(exc))
            return None
        for loan in loans:
            loan["DueDate"] = due_date_for(loan["BorrowTime"])
        return {"book": book, "loans": loans, "reservations": reservations}


book_service = BookService()
