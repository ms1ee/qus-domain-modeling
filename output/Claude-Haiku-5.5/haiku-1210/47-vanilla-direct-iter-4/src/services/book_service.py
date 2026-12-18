"""Book catalogue management: CRUD, search, inventory maintenance and status queries."""
from services.auth_service import auth_service
from utils.database import DatabaseError, db_manager, fetch_all, run
from utils.logger import log_operation
from utils.validators import clean_text, validator

BOOK_FIELDS = (
    "BookName, BookId, Auth, Category, Publisher, PublishTime, "
    "NumStorage, NumCanBorrow, NumBookinged, CreateTime, UpdateTime"
)

SEARCH_MODES = ("title", "author", "category", "id", "publisher")

UPDATABLE_FIELDS = ("BookName", "Auth", "Category", "Publisher", "PublishTime", "NumStorage")
OPTIONAL_FIELDS = ("Category", "Publisher", "PublishTime")


class BookService:
    """Provides CRUD, search and inventory operations on books."""

    def add_book(self, book_name, book_id, auth, category=None, publisher=None,
                 publish_time=None, num_storage=0):
        """Add a book. Returns (success, message)."""
        title = clean_text(book_name)
        bid = clean_text(book_id)
        author = clean_text(auth)
        cat = clean_text(category)
        pub = clean_text(publisher)
        pdate = clean_text(publish_time)
        stock_text = clean_text(num_storage) or "0"

        checks = [
            validator.validate_book_name(title),
            validator.validate_book_id(bid),
            validator.validate_author(author),
            validator.validate_stock(stock_text),
        ]
        if cat:
            checks.append(validator.validate_category(cat))
        if pub:
            checks.append(validator.validate_publisher(pub))
        if pdate:
            checks.append(validator.validate_date(pdate))
        for ok, msg in checks:
            if not ok:
                return False, msg

        stock = int(stock_text)
        if self.get_book_by_id(bid) is not None:
            return False, f"Book ID {bid} already exists."
        try:
            db_manager.execute_update(
                "INSERT INTO book (BookName, BookId, Auth, Category, Publisher, PublishTime, "
                "NumStorage, NumCanBorrow, NumBookinged) VALUES (?, ?, ?, ?, ?, ?, ?, ?, 0)",
                (title, bid, author, cat or None, pub or None, pdate or None, stock, stock),
            )
        except DatabaseError:
            return False, "Adding the book failed due to a database error."
        log_operation("BOOK_ADD", auth_service.current_operator(), f"Added book {bid} '{title}' stock={stock}")
        return True, f"Book '{title}' ({bid}) added successfully with stock {stock}."

    def get_book_by_id(self, book_id):
        """Return the book record or None."""
        bid = clean_text(book_id)
        if not bid:
            return None
        try:
            rows = db_manager.execute_query(f"SELECT {BOOK_FIELDS} FROM book WHERE BookId = ?", (bid,))
        except DatabaseError:
            return None
        return rows[0] if rows else None

    def get_all_books(self):
        try:
            return db_manager.execute_query(f"SELECT {BOOK_FIELDS} FROM book ORDER BY BookId")
        except DatabaseError:
            return []

    def count_books(self):
        try:
            return db_manager.execute_query("SELECT COUNT(*) AS cnt FROM book")[0]["cnt"]
        except DatabaseError:
            return 0

    def update_book(self, book_id, **changes):
        """Update book fields. Stock changes keep inventory counts consistent.

        Returns (success, message).
        """
        bid = clean_text(book_id)
        if not changes:
            return False, "No changes were provided."
        checkers = {
            "BookName": validator.validate_book_name,
            "Auth": validator.validate_author,
            "Category": validator.validate_category,
            "Publisher": validator.validate_publisher,
            "PublishTime": validator.validate_date,
        }
        assignments, params, changed = [], [], []
        new_storage = None
        for field, raw in changes.items():
            if field not in UPDATABLE_FIELDS:
                return False, f"Field '{field}' cannot be updated."
            if field == "NumStorage":
                ok, msg = validator.validate_stock(raw)
                if not ok:
                    return False, msg
                new_storage = int(clean_text(raw))
                changed.append(field)
                continue
            text = clean_text(raw)
            if text == "" and field in OPTIONAL_FIELDS:
                value = None
            else:
                ok, msg = checkers[field](text)
                if not ok:
                    return False, msg
                value = text
            assignments.append(f"{field} = ?")
            params.append(value)
            changed.append(field)

        try:
            with db_manager.transaction() as conn:
                rows = fetch_all(conn, "SELECT * FROM book WHERE BookId = ?", (bid,))
                if not rows:
                    return False, "Book not found."
                current = rows[0]
                if new_storage is not None:
                    if new_storage < current["NumBookinged"]:
                        return False, (
                            f"Stock cannot be lower than the current reservation count "
                            f"({current['NumBookinged']})."
                        )
                    on_loan = current["NumStorage"] - current["NumCanBorrow"]
                    if new_storage < on_loan:
                        return False, f"Stock cannot be lower than the number of copies on loan ({on_loan})."
                    assignments += ["NumStorage = ?", "NumCanBorrow = ?"]
                    params += [new_storage, new_storage - on_loan]
                if not assignments:
                    return False, "Nothing to update."
                assignments.append("UpdateTime = CURRENT_TIMESTAMP")
                run(conn, f"UPDATE book SET {', '.join(assignments)} WHERE BookId = ?", tuple(params + [bid]))
        except DatabaseError:
            return False, "Update failed due to a database error."
        log_operation("BOOK_UPDATE", auth_service.current_operator(),
                      f"Updated book {bid}: {', '.join(changed)}")
        return True, f"Book {bid} updated successfully."

    def delete_book(self, book_id):
        """Delete a book that has no circulation records. Returns (success, message)."""
        bid = clean_text(book_id)
        if not bid:
            return False, "Book ID cannot be empty."
        try:
            with db_manager.transaction() as conn:
                if not fetch_all(conn, "SELECT BookId FROM book WHERE BookId = ?", (bid,)):
                    return False, "Book not found."
                records = fetch_all(
                    conn,
                    "SELECT (SELECT COUNT(*) FROM user_book WHERE BookId = ?) + "
                    "(SELECT COUNT(*) FROM loan_history WHERE BookId = ?) AS cnt",
                    (bid, bid),
                )[0]["cnt"]
                if records:
                    return False, "This book has circulation records and cannot be deleted."
                run(conn, "DELETE FROM book WHERE BookId = ?", (bid,))
        except DatabaseError:
            return False, "Deletion failed due to a database error."
        log_operation("BOOK_DELETE", auth_service.current_operator(), f"Deleted book {bid}")
        return True, f"Book {bid} has been deleted."

    def search_books(self, by, keyword):
        """Search books. by is one of: title (partial), author, category, id, publisher (exact)."""
        key = clean_text(keyword)
        if by not in SEARCH_MODES or not key:
            return []
        base = f"SELECT {BOOK_FIELDS} FROM book WHERE "
        try:
            if by == "title":
                escaped = key.replace("\\", "\\\\").replace("%", "\\%").replace("_", "\\_")
                rows = db_manager.execute_query(
                    base + "BookName LIKE ? ESCAPE '\\' ORDER BY BookName", (f"%{escaped}%",)
                )
            else:
                column = {"author": "Auth", "category": "Category", "id": "BookId", "publisher": "Publisher"}[by]
                rows = db_manager.execute_query(base + f"{column} = ? ORDER BY BookId", (key,))
        except DatabaseError:
            return []
        return rows

    def get_book_status(self, book_id):
        """Return detailed book information with circulation status, or None."""
        book = self.get_book_by_id(book_id)
        if book is None:
            return None
        bid = book["BookId"]
        try:
            loans = db_manager.execute_query(
                "SELECT ub.StudentId, u.Name, ub.BorrowTime FROM user_book ub "
                "JOIN user u ON u.StudentId = ub.StudentId "
                "WHERE ub.BookId = ? AND ub.BorrowState = 1 ORDER BY ub.BorrowTime",
                (bid,),
            )
            reservations = db_manager.execute_query(
                "SELECT ub.BookingState AS QueueNumber, ub.StudentId, u.Name "
                "FROM user_book ub JOIN user u ON u.StudentId = ub.StudentId "
                "WHERE ub.BookId = ? AND ub.BookingState > 0 ORDER BY ub.BookingState",
                (bid,),
            )
            total = db_manager.execute_query(
                "SELECT COUNT(*) AS cnt FROM loan_history WHERE BookId = ?", (bid,)
            )[0]["cnt"]
        except DatabaseError:
            return None
        return {"book": book, "loans": loans, "reservations": reservations, "total_loans": total}

    def add_book_record_check(self, book_id):
        """Return (True, '') if the book ID is free to use, otherwise (False, message)."""
        ok, msg = validator.validate_book_id(book_id)
        if not ok:
            return ok, msg
        if self.get_book_by_id(book_id) is not None:
            return False, f"Book ID {clean_text(book_id)} already exists."
        return True, ""


book_service = BookService()
