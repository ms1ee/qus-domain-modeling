"""Book information management service (CRUD, search, status)."""

from services.auth_service import auth_service
from utils.database import db_manager, DatabaseError
from utils.logger import log_operation
from utils.validators import validator, clean_text, blank_to_none

SEARCH_CRITERIA = ("title", "author", "category", "book_id", "publisher")


def _actor():
    return auth_service.current_student_id() or "system"


class BookService:
    """Book CRUD operations and inventory maintenance."""

    def add_book(self, book_name, book_id, auth, category=None, publisher=None,
                 publish_time=None, num_storage=0):
        """Add a book with all 7 attributes. Returns (success, message)."""
        checks = [
            validator.validate_book_title(book_name),
            validator.validate_book_id(book_id),
            validator.validate_author(auth),
            validator.validate_category(category),
            validator.validate_publisher(publisher),
            validator.validate_optional_date(publish_time),
            validator.validate_stock(num_storage),
        ]
        for ok, message in checks:
            if not ok:
                return False, message
        clean_id = clean_text(book_id)
        title = clean_text(book_name)
        stock = int(clean_text(num_storage))
        try:
            existing = db_manager.execute_query("SELECT BookId FROM book WHERE BookId = ?", (clean_id,))
            if existing:
                return False, f"Book ID '{clean_id}' already exists."
            db_manager.execute_update(
                "INSERT INTO book (BookName, BookId, Auth, Category, Publisher, PublishTime, "
                "NumStorage, NumCanBorrow, NumBookinged) VALUES (?, ?, ?, ?, ?, ?, ?, ?, 0)",
                (title, clean_id, clean_text(auth), blank_to_none(category),
                 blank_to_none(publisher), blank_to_none(publish_time), stock, stock),
            )
        except DatabaseError as exc:
            return False, str(exc)
        log_operation("BOOK_ADD", _actor(), f"book_id={clean_id} title={title} stock={stock}")
        return True, f"Book '{title}' (ID: {clean_id}) added successfully with {stock} copies."

    def get_book_by_id(self, book_id):
        try:
            rows = db_manager.execute_query("SELECT * FROM book WHERE BookId = ?", (clean_text(book_id),))
        except DatabaseError:
            return None
        return rows[0] if rows else None

    def get_all_books(self):
        try:
            return db_manager.execute_query("SELECT * FROM book ORDER BY BookId")
        except DatabaseError:
            return []

    def search_books(self, criteria, keyword):
        """Search books. criteria: title (fuzzy), author, category, book_id, publisher."""
        if criteria not in SEARCH_CRITERIA:
            return []
        text = clean_text(keyword)
        if not text:
            return []
        try:
            if criteria == "title":
                escaped = text.replace("\\", "\\\\").replace("%", "\\%").replace("_", "\\_")
                return db_manager.execute_query(
                    "SELECT * FROM book WHERE BookName LIKE ? ESCAPE '\\' ORDER BY BookName",
                    (f"%{escaped}%",),
                )
            column = {"author": "Auth", "category": "Category",
                      "book_id": "BookId", "publisher": "Publisher"}[criteria]
            return db_manager.execute_query(
                f"SELECT * FROM book WHERE {column} = ? ORDER BY BookName", (text,)
            )
        except DatabaseError:
            return []

    def update_book(self, book_id, **changes):
        """Update book fields. Accepted keys: book_name, auth, category, publisher,
        publish_time, num_storage. Returns (success, message)."""
        clean_id = clean_text(book_id)
        if not changes:
            return False, "No changes were provided."
        updates = {}
        for key, value in changes.items():
            if key == "book_name":
                ok, message = validator.validate_book_title(value)
                updates["BookName"] = clean_text(value)
            elif key == "auth":
                ok, message = validator.validate_author(value)
                updates["Auth"] = clean_text(value)
            elif key == "category":
                ok, message = validator.validate_category(value)
                updates["Category"] = blank_to_none(value)
            elif key == "publisher":
                ok, message = validator.validate_publisher(value)
                updates["Publisher"] = blank_to_none(value)
            elif key == "publish_time":
                ok, message = validator.validate_optional_date(value)
                updates["PublishTime"] = blank_to_none(value)
            elif key == "num_storage":
                ok, message = validator.validate_stock(value)
                updates["NumStorage"] = int(clean_text(value)) if ok else None
            else:
                return False, f"Unknown field '{key}'."
            if not ok:
                return False, message
        try:
            with db_manager.transaction() as conn:
                rows = db_manager.fetch(conn, "SELECT * FROM book WHERE BookId = ?", (clean_id,))
                if not rows:
                    return False, f"Book ID '{clean_id}' was not found."
                book = rows[0]
                if "NumStorage" in updates:
                    new_total = updates["NumStorage"]
                    on_loan = book["NumStorage"] - book["NumCanBorrow"]
                    if new_total < on_loan:
                        return False, f"Stock cannot be lower than the {on_loan} copy(ies) currently on loan."
                    if new_total < book["NumBookinged"]:
                        return False, (f"Stock cannot be lower than the {book['NumBookinged']} "
                                       f"pending reservation(s).")
                    updates["NumCanBorrow"] = new_total - on_loan
                assignments = ", ".join(f"{column} = ?" for column in updates)
                db_manager.write(
                    conn,
                    f"UPDATE book SET {assignments}, UpdateTime = CURRENT_TIMESTAMP WHERE BookId = ?",
                    list(updates.values()) + [clean_id],
                )
        except DatabaseError as exc:
            return False, str(exc)
        log_operation("BOOK_UPDATE", _actor(), f"book_id={clean_id} fields={sorted(changes)}")
        return True, "Book information updated successfully."

    def delete_book(self, book_id):
        """Delete a book that has no circulation records. Returns (success, message)."""
        clean_id = clean_text(book_id)
        try:
            with db_manager.transaction() as conn:
                rows = db_manager.fetch(conn, "SELECT BookName FROM book WHERE BookId = ?", (clean_id,))
                if not rows:
                    return False, f"Book ID '{clean_id}' was not found."
                title = rows[0]["BookName"]
                records = db_manager.fetch(
                    conn, "SELECT COUNT(*) AS total FROM user_book WHERE BookId = ?", (clean_id,)
                )
                if records[0]["total"] > 0:
                    return False, (f"'{title}' has circulation records and cannot be deleted.")
                db_manager.write(conn, "DELETE FROM book WHERE BookId = ?", (clean_id,))
        except DatabaseError as exc:
            return False, str(exc)
        log_operation("BOOK_DELETE", _actor(), f"book_id={clean_id} title={title}")
        return True, f"Book '{title}' (ID: {clean_id}) has been deleted."

    def get_book_status(self, book_id):
        """Return book details with current loans and reservation queue, or None."""
        clean_id = clean_text(book_id)
        book = self.get_book_by_id(clean_id)
        if book is None:
            return None
        try:
            loans = db_manager.execute_query(
                "SELECT ub.StudentId, u.Name, ub.BorrowTime FROM user_book ub "
                "JOIN user u ON u.StudentId = ub.StudentId "
                "WHERE ub.BookId = ? AND ub.BorrowState = 1 ORDER BY ub.BorrowTime",
                (clean_id,),
            )
            queue = db_manager.execute_query(
                "SELECT ub.StudentId, u.Name, ub.BookingState FROM user_book ub "
                "JOIN user u ON u.StudentId = ub.StudentId "
                "WHERE ub.BookId = ? AND ub.BookingState > 0 ORDER BY ub.BookingState",
                (clean_id,),
            )
        except DatabaseError:
            loans, queue = [], []
        return {
            "book": book,
            "on_loan": book["NumStorage"] - book["NumCanBorrow"],
            "loans": loans,
            "queue": queue,
        }


book_service = BookService()
