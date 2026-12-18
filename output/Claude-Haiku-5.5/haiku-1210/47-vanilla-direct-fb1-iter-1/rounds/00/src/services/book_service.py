"""Book inventory service: CRUD, search, status and inventory maintenance."""
from config.settings import LOW_STOCK_THRESHOLD
from services.auth_service import auth_service
from services.borrow_service import assign_next_reservation
from utils.database import DatabaseError, db_manager
from utils.logger import log_operation
from utils.validators import validator


class BookService:
    """Business logic for book records."""

    def _validate_fields(self, book_name, book_id, auth, category, publisher, publish_time):
        checks = [
            validator.validate_book_id(book_id),
            validator.validate_book_name(book_name),
            validator.validate_author(auth),
            validator.validate_category(category or ""),
            validator.validate_publisher(publisher or ""),
        ]
        if publish_time:
            checks.append(validator.validate_date(publish_time))
        for valid, error in checks:
            if not valid:
                return False, error
        return True, ""

    def add_book(self, book_name, book_id, auth, category=None, publisher=None, publish_time=None, num_storage=0):
        valid, error = self._validate_fields(book_name, book_id, auth, category, publisher, publish_time)
        if not valid:
            return False, error
        valid, error = validator.validate_non_negative_int(num_storage)
        if not valid:
            return False, f"Stock quantity: {error}"
        quantity = int(str(num_storage).strip())
        if self.get_book_by_id(book_id) is not None:
            return False, "A book with this ID already exists."
        try:
            db_manager.execute_update(
                "INSERT INTO book (BookName, BookId, Auth, Category, Publisher, PublishTime, "
                "NumStorage, NumCanBorrow, NumBookinged) VALUES (?, ?, ?, ?, ?, ?, ?, ?, 0)",
                (book_name, book_id, auth, category or None, publisher or None, publish_time or None,
                 quantity, quantity),
            )
        except DatabaseError:
            return False, "Failed to add the book because of a database error."
        log_operation("BOOK_ADD", auth_service.actor_id(), f"Added book {book_id} ({book_name})")
        return True, f"Book '{book_name}' ({book_id}) added successfully."

    def get_book_by_id(self, book_id):
        try:
            rows = db_manager.execute_query("SELECT * FROM book WHERE BookId = ?", (book_id,))
        except DatabaseError:
            return None
        return rows[0] if rows else None

    def get_all_books(self):
        try:
            return db_manager.execute_query("SELECT * FROM book ORDER BY BookId")
        except DatabaseError:
            return []

    def update_book(self, book_id, book_name=None, auth=None, category=None, publisher=None,
                    publish_time=None, num_storage=None):
        """Update fields that are not None. Pass "" for optional text fields to clear them."""
        book = self.get_book_by_id(book_id)
        if book is None:
            return False, "No book with that ID exists."
        checks = []
        if book_name is not None:
            checks.append(validator.validate_book_name(book_name))
        if auth is not None:
            checks.append(validator.validate_author(auth))
        if category:
            checks.append(validator.validate_category(category))
        if publisher:
            checks.append(validator.validate_publisher(publisher))
        if publish_time:
            checks.append(validator.validate_date(publish_time))
        if num_storage is not None:
            checks.append(validator.validate_non_negative_int(num_storage))
        for valid, error in checks:
            if not valid:
                return False, error

        assignments, params = [], []
        if book_name is not None:
            assignments.append("BookName = ?")
            params.append(book_name)
        if auth is not None:
            assignments.append("Auth = ?")
            params.append(auth)
        if category is not None:
            assignments.append("Category = ?")
            params.append(category or None)
        if publisher is not None:
            assignments.append("Publisher = ?")
            params.append(publisher or None)
        if publish_time is not None:
            assignments.append("PublishTime = ?")
            params.append(publish_time or None)
        delta = 0
        if num_storage is not None:
            new_stock = int(str(num_storage).strip())
            delta = new_stock - book["NumStorage"]
            new_available = book["NumCanBorrow"] + delta
            if new_available < 0:
                return False, "Stock cannot be reduced below the number of copies currently available."
            assignments += ["NumStorage = ?", "NumCanBorrow = ?"]
            params += [new_stock, new_available]
        if not assignments:
            return False, "Nothing to update."

        sql = f"UPDATE book SET {', '.join(assignments)}, UpdateTime = CURRENT_TIMESTAMP WHERE BookId = ?"
        try:
            with db_manager.transaction() as conn:
                conn.execute(sql, tuple(params + [book_id]))
                if delta > 0:
                    for _ in range(delta):
                        if assign_next_reservation(conn, book_id) is None:
                            break
        except DatabaseError:
            return False, "Update failed because of a database error."
        log_operation("BOOK_UPDATE", auth_service.actor_id(), f"Updated book {book_id}")
        return True, "Book information updated successfully."

    def delete_book(self, book_id):
        """Delete a book. Only books without circulation records can be deleted."""
        book = self.get_book_by_id(book_id)
        if book is None:
            return False, "No book with that ID exists."
        try:
            with db_manager.transaction() as conn:
                total = conn.execute(
                    "SELECT COUNT(*) AS total FROM user_book WHERE BookId = ?", (book_id,)
                ).fetchone()["total"]
                if total:
                    return False, "This book has circulation records and cannot be deleted."
                conn.execute("DELETE FROM book WHERE BookId = ?", (book_id,))
        except DatabaseError:
            return False, "Deletion failed because of a database error."
        log_operation("BOOK_DELETE", auth_service.actor_id(), f"Deleted book {book_id}")
        return True, f"Book '{book['BookName']}' ({book_id}) deleted."

    def search_books(self, title=None, author=None, category=None, publisher=None, book_id=None):
        """Multi-condition search. Title is a fuzzy match; other fields are exact. Conditions are ANDed."""
        conditions, params = [], []
        if title:
            escaped = title.replace("\\", "\\\\").replace("%", "\\%").replace("_", "\\_")
            conditions.append("BookName LIKE ? ESCAPE '\\'")
            params.append(f"%{escaped}%")
        if author:
            conditions.append("Auth = ?")
            params.append(author)
        if category:
            conditions.append("Category = ?")
            params.append(category)
        if publisher:
            conditions.append("Publisher = ?")
            params.append(publisher)
        if book_id:
            conditions.append("BookId = ?")
            params.append(book_id)
        sql = "SELECT * FROM book"
        if conditions:
            sql += " WHERE " + " AND ".join(conditions)
        sql += " ORDER BY BookName"
        try:
            return db_manager.execute_query(sql, params)
        except DatabaseError:
            return []

    def get_book_status(self, book_id):
        """Return {'book': ..., 'records': [...]} or None if the book does not exist."""
        book = self.get_book_by_id(book_id)
        if book is None:
            return None
        try:
            records = db_manager.execute_query(
                "SELECT ub.StudentId, u.Name, ub.BorrowTime, ub.ReturnTime, ub.BorrowState, ub.BookingState "
                "FROM user_book ub JOIN user u ON u.StudentId = ub.StudentId "
                "WHERE ub.BookId = ? ORDER BY ub.BorrowTime DESC",
                (book_id,),
            )
        except DatabaseError:
            return None
        return {"book": book, "records": records}

    def low_stock_books(self, threshold=LOW_STOCK_THRESHOLD):
        try:
            return db_manager.execute_query(
                "SELECT BookId, BookName, NumStorage FROM book WHERE NumStorage < ? ORDER BY NumStorage, BookName",
                (threshold,),
            )
        except DatabaseError:
            return []


book_service = BookService()
