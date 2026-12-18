"""Book information management, search and inventory queries."""
from config.settings import LOW_STOCK_THRESHOLD
from models.book import Book
from services.auth_service import auth_service
from utils.database import DB_ERRORS, db_manager
from utils.logger import log_error, log_operation
from utils.validators import validator

BOOK_COLUMNS = (
    "BookName, BookId, Auth, Category, Publisher, PublishTime, "
    "NumStorage, NumCanBorrow, NumBookinged, CreateTime, UpdateTime"
)

UPDATABLE_FIELDS = {
    "book_name": "BookName",
    "author": "Auth",
    "category": "Category",
    "publisher": "Publisher",
    "publish_time": "PublishTime",
    "num_storage": "NumStorage",
}


def _clean(value):
    return "" if value is None else str(value).strip()


def _clean_optional(value):
    if value is None:
        return None
    text = str(value).strip()
    return text or None


def _actor():
    user = auth_service.current_user
    return user.student_id if user is not None else "system"


class BookService:
    """CRUD, search and inventory operations for books."""

    def add_book(self, book_name, book_id, auth, category=None, publisher=None, publish_time=None, num_storage=0):
        """Add a book with all 7 data items. Returns (success, message)."""
        book_name = _clean(book_name)
        book_id = _clean(book_id)
        auth = _clean(auth)
        category = _clean_optional(category)
        publisher = _clean_optional(publisher)
        publish_time = _clean_optional(publish_time)
        num_storage = 0 if num_storage in (None, "") else num_storage

        checks = [
            validator.validate_book_name(book_name),
            validator.validate_book_id(book_id),
            validator.validate_author(auth),
            validator.validate_category(category),
            validator.validate_publisher(publisher),
            validator.validate_quantity(num_storage),
        ]
        if publish_time is not None:
            checks.append(validator.validate_date(publish_time))
        for ok, error in checks:
            if not ok:
                return False, error

        stock = int(num_storage)
        duplicate = False
        try:
            with db_manager.transaction() as conn:
                exists = conn.execute("SELECT 1 FROM book WHERE BookId = ?", (book_id,)).fetchone()
                if exists is not None:
                    duplicate = True
                else:
                    conn.execute(
                        "INSERT INTO book (BookName, BookId, Auth, Category, Publisher, PublishTime, "
                        "NumStorage, NumCanBorrow, NumBookinged, CreateTime, UpdateTime) "
                        "VALUES (?, ?, ?, ?, ?, ?, ?, ?, 0, CURRENT_TIMESTAMP, CURRENT_TIMESTAMP)",
                        (book_name, book_id, auth, category, publisher, publish_time, stock, stock),
                    )
        except DB_ERRORS as exc:
            log_error("BOOK_ADD", str(exc))
            return False, "Adding the book failed because of a database error."

        if duplicate:
            return False, f"Book ID '{book_id}' already exists."
        log_operation("BOOK_ADD", _actor(), f"book_id={book_id} title={book_name} stock={stock}")
        return True, f"Book '{book_name}' (ID: {book_id}) added successfully with stock {stock}."

    def get_book_by_id(self, book_id):
        """Return the Book with this ID, or None."""
        if book_id is None:
            return None
        try:
            rows = db_manager.execute_query(
                f"SELECT {BOOK_COLUMNS} FROM book WHERE BookId = ?", (_clean(book_id),)
            )
        except DB_ERRORS:
            return None
        return Book.from_row(rows[0]) if rows else None

    def get_all_books(self):
        """Return every book ordered by title."""
        try:
            rows = db_manager.execute_query(f"SELECT {BOOK_COLUMNS} FROM book ORDER BY BookName, BookId")
        except DB_ERRORS:
            return []
        return [Book.from_row(row) for row in rows]

    def update_book(self, book_id, **changes):
        """Update book fields (book_name, author, category, publisher, publish_time, num_storage)."""
        book_id = _clean(book_id)
        if not changes:
            return False, "No changes were provided."
        unknown = [key for key in changes if key not in UPDATABLE_FIELDS]
        if unknown:
            return False, f"Unsupported field(s): {', '.join(unknown)}."

        checks = []
        for key, value in changes.items():
            if key == "book_name":
                checks.append(validator.validate_book_name(_clean(value)))
            elif key == "author":
                checks.append(validator.validate_author(_clean(value)))
            elif key == "category":
                checks.append(validator.validate_category(_clean_optional(value)))
            elif key == "publisher":
                checks.append(validator.validate_publisher(_clean_optional(value)))
            elif key == "publish_time":
                if _clean_optional(value) is not None:
                    checks.append(validator.validate_date(_clean(value)))
            elif key == "num_storage":
                checks.append(validator.validate_quantity(value))
        for ok, error in checks:
            if not ok:
                return False, error

        try:
            with db_manager.transaction() as conn:
                result = self._update_in_tx(conn, book_id, changes)
        except DB_ERRORS as exc:
            log_error("BOOK_UPDATE", str(exc))
            return False, "Update failed because of a database error."
        if result[0]:
            log_operation("BOOK_UPDATE", _actor(), f"book_id={book_id} fields={','.join(changes)}")
        return result

    @staticmethod
    def _stored_value(key, value):
        if key in ("category", "publisher", "publish_time"):
            return _clean_optional(value)
        return _clean(value)

    def _update_in_tx(self, conn, book_id, changes):
        row = conn.execute(
            "SELECT NumStorage, NumCanBorrow, NumBookinged FROM book WHERE BookId = ?", (book_id,)
        ).fetchone()
        if row is None:
            return False, f"Book ID '{book_id}' does not exist."

        assignments, params = [], []
        for key, value in changes.items():
            if key == "num_storage":
                new_storage = int(value)
                old_available = int(row["NumCanBorrow"])
                on_loan = int(row["NumStorage"]) - old_available
                if new_storage < on_loan:
                    return False, f"Stock cannot be lower than the {on_loan} copies currently on loan."
                if new_storage < int(row["NumBookinged"]):
                    return False, f"Stock cannot be lower than the {row['NumBookinged']} active reservation(s)."
                assignments += ["NumStorage = ?", "NumCanBorrow = ?"]
                params += [new_storage, new_storage - on_loan]
            else:
                assignments.append(f"{UPDATABLE_FIELDS[key]} = ?")
                params.append(self._stored_value(key, value))

        assignments.append("UpdateTime = CURRENT_TIMESTAMP")
        params.append(book_id)
        conn.execute(f"UPDATE book SET {', '.join(assignments)} WHERE BookId = ?", params)
        return True, f"Book '{book_id}' has been modified successfully. The changes are saved."

    def delete_book(self, book_id):
        """Delete a book that has no circulation records. Returns (success, message)."""
        book_id = _clean(book_id)
        try:
            with db_manager.transaction() as conn:
                result = self._delete_in_tx(conn, book_id)
        except DB_ERRORS as exc:
            log_error("BOOK_DELETE", str(exc))
            return False, "Deletion failed because of a database error."
        if result[0]:
            log_operation("BOOK_DELETE", _actor(), f"book_id={book_id}")
        return result

    @staticmethod
    def _delete_in_tx(conn, book_id):
        row = conn.execute("SELECT BookName FROM book WHERE BookId = ?", (book_id,)).fetchone()
        if row is None:
            return False, f"Book ID '{book_id}' does not exist."
        records = conn.execute(
            "SELECT COUNT(*) AS n FROM user_book WHERE BookId = ?", (book_id,)
        ).fetchone()["n"]
        if records:
            return False, "This book has circulation records and cannot be deleted."
        conn.execute("DELETE FROM book WHERE BookId = ?", (book_id,))
        return True, f"Book '{row['BookName']}' (ID: {book_id}) has been deleted."

    def search_books(self, title=None, author=None, category=None, book_id=None, publisher=None):
        """Multi-condition search. Title is a fuzzy match; other fields are exact matches."""
        clauses, params = [], []
        if title:
            escaped = str(title).strip().replace("\\", "\\\\").replace("%", "\\%").replace("_", "\\_")
            clauses.append("BookName LIKE ? ESCAPE '\\'")
            params.append(f"%{escaped}%")
        if author:
            clauses.append("Auth = ?")
            params.append(_clean(author))
        if category:
            clauses.append("Category = ?")
            params.append(_clean(category))
        if book_id:
            clauses.append("BookId = ?")
            params.append(_clean(book_id))
        if publisher:
            clauses.append("Publisher = ?")
            params.append(_clean(publisher))

        sql = f"SELECT {BOOK_COLUMNS} FROM book"
        if clauses:
            sql += " WHERE " + " AND ".join(clauses)
        sql += " ORDER BY BookName, BookId"
        try:
            rows = db_manager.execute_query(sql, params)
        except DB_ERRORS:
            return []
        return [Book.from_row(row) for row in rows]

    def get_book_status(self, book_id):
        """Detailed book information with borrowers, reservation queue and history."""
        book = self.get_book_by_id(book_id)
        if book is None:
            return None
        try:
            borrowers = db_manager.execute_query(
                "SELECT ub.StudentId, u.Name AS UserName, ub.BorrowTime FROM user_book ub "
                "LEFT JOIN user u ON u.StudentId = ub.StudentId "
                "WHERE ub.BookId = ? AND ub.BorrowState = 1 ORDER BY ub.BorrowTime",
                (book.book_id,),
            )
            reservations = db_manager.execute_query(
                "SELECT ub.StudentId, u.Name AS UserName, ub.BookingState FROM user_book ub "
                "LEFT JOIN user u ON u.StudentId = ub.StudentId "
                "WHERE ub.BookId = ? AND ub.BookingState > 0 ORDER BY ub.BookingState",
                (book.book_id,),
            )
            returned = db_manager.execute_query(
                "SELECT COUNT(*) AS n FROM user_book WHERE BookId = ? AND BorrowState = 0 "
                "AND BookingState = 0 AND ReturnTime IS NOT NULL",
                (book.book_id,),
            )
        except DB_ERRORS:
            return None
        return {
            "book": book,
            "borrowers": borrowers,
            "reservations": reservations,
            "returned_count": int(returned[0]["n"]) if returned else 0,
        }

    def get_low_stock_books(self, threshold=LOW_STOCK_THRESHOLD):
        """Books whose stock quantity is below the threshold: list of dicts."""
        try:
            rows = db_manager.execute_query(
                "SELECT BookName, BookId, NumStorage FROM book WHERE NumStorage < ? ORDER BY NumStorage, BookName",
                (threshold,),
            )
        except DB_ERRORS:
            return []
        return [
            {"book_name": row["BookName"], "book_id": row["BookId"], "num_storage": int(row["NumStorage"])}
            for row in rows
        ]

    def get_circulation_frequency(self):
        """Circulation count per book, sorted by frequency (descending)."""
        try:
            rows = db_manager.execute_query(
                "SELECT b.BookId AS BookId, b.BookName AS BookName, COUNT(ub.StudentId) AS Times "
                "FROM book b LEFT JOIN user_book ub ON ub.BookId = b.BookId AND ub.BookingState = 0 "
                "GROUP BY b.BookId, b.BookName ORDER BY Times DESC, b.BookName"
            )
        except DB_ERRORS:
            return []
        result = [
            {"book_id": row["BookId"], "book_name": row["BookName"], "times": int(row["Times"])}
            for row in rows
        ]
        result.sort(key=lambda item: (-item["times"], item["book_name"]))
        return result


book_service = BookService()
