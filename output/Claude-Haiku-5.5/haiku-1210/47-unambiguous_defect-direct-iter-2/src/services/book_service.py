"""Book catalogue management: CRUD, multi-condition search, status, low-stock report and import/export."""
from config.settings import LOW_STOCK_THRESHOLD
from services.context import current_actor
from services.reservation_queue import count_active_loans
from utils.database import DatabaseError, db_manager
from utils.file_io import read_records, write_json
from utils.logger import log_operation
from utils.validators import clean_optional, validator

BOOK_EXPORT_FIELDS = [
    "BookName", "BookId", "Auth", "Category", "Publisher", "PublishTime",
    "NumStorage", "NumCanBorrow", "NumBookinged",
]


def _escape_like(text):
    return text.replace("\\", "\\\\").replace("%", "\\%").replace("_", "\\_")


class BookService:
    """Business operations on books and their inventory."""

    @staticmethod
    def _query(sql, params=()):
        try:
            return db_manager.execute_query(sql, params)
        except DatabaseError:
            return []

    @staticmethod
    def _validate_fields(book_name, book_id, auth, category, publisher, publish_time, num_storage):
        checks = [
            validator.validate_book_name(book_name),
            validator.validate_book_id(book_id),
            validator.validate_author(auth),
            validator.validate_category(category),
            validator.validate_publisher(publisher),
        ]
        if clean_optional(publish_time) is not None:
            checks.append(validator.validate_date(publish_time))
        if num_storage is not None:
            checks.append(validator.validate_stock(num_storage))
        for ok, error in checks:
            if not ok:
                return False, error
        return True, ""

    def add_book(self, book_name, book_id, auth, category=None, publisher=None, publish_time=None, num_storage=0):
        """Add a new book with all 7 information items. Duplicate book IDs are rejected."""
        stock_value = 0 if num_storage in (None, "") else num_storage
        ok, error = self._validate_fields(book_name, book_id, auth, category, publisher, publish_time, stock_value)
        if not ok:
            return False, error
        bid = str(book_id).strip()
        name = str(book_name).strip()
        stock = int(str(stock_value).strip())
        exists = False
        try:
            with db_manager.transaction() as cur:
                cur.execute("SELECT 1 FROM book WHERE BookId = ?", (bid,))
                if cur.fetchone():
                    exists = True
                else:
                    cur.execute(
                        "INSERT INTO book (BookName, BookId, Auth, Category, Publisher, PublishTime, "
                        "NumStorage, NumCanBorrow, NumBookinged) VALUES (?, ?, ?, ?, ?, ?, ?, ?, 0)",
                        (name, bid, str(auth).strip(), clean_optional(category), clean_optional(publisher),
                         clean_optional(publish_time), stock, stock),
                    )
        except DatabaseError:
            return False, "Adding the book failed because of a database error."
        if exists:
            return False, f"Book ID '{bid}' already exists. Use the update function to modify its record."
        log_operation("add book", current_actor(), f"id={bid} title={name} stock={stock}")
        return True, f"Book '{name}' (ID: {bid}) added with {stock} copies."

    def get_book_by_id(self, book_id):
        if book_id is None:
            return None
        rows = self._query("SELECT * FROM book WHERE BookId = ?", (str(book_id).strip(),))
        return rows[0] if rows else None

    def get_all_books(self):
        return self._query("SELECT * FROM book ORDER BY BookId")

    def search_books(self, title=None, author=None, category=None, publisher=None, book_id=None):
        """Multi-condition search. Title is a partial match; other fields are exact matches."""
        clauses, params = [], []
        if clean_optional(title):
            clauses.append("BookName LIKE ? ESCAPE '\\'")
            params.append(f"%{_escape_like(str(title).strip())}%")
        if clean_optional(author):
            clauses.append("Auth = ? COLLATE NOCASE")
            params.append(str(author).strip())
        if clean_optional(category):
            clauses.append("Category = ? COLLATE NOCASE")
            params.append(str(category).strip())
        if clean_optional(publisher):
            clauses.append("Publisher = ? COLLATE NOCASE")
            params.append(str(publisher).strip())
        if clean_optional(book_id):
            clauses.append("BookId = ?")
            params.append(str(book_id).strip())
        sql = "SELECT * FROM book"
        if clauses:
            sql += " WHERE " + " AND ".join(clauses)
        sql += " ORDER BY BookName"
        return self._query(sql, params)

    def search_by_title(self, keyword):
        return self.search_books(title=keyword)

    def search_by_author(self, author):
        return self.search_books(author=author)

    def search_by_category(self, category):
        return self.search_books(category=category)

    def search_by_publisher(self, publisher):
        return self.search_books(publisher=publisher)

    def search_by_book_id(self, book_id):
        return self.search_books(book_id=book_id)

    def update_book(self, book_id, book_name=None, auth=None, category=None, publisher=None,
                    publish_time=None, num_storage=None):
        """Update book fields. None means unchanged; an empty string clears an optional field."""
        book = self.get_book_by_id(book_id)
        if book is None:
            return False, "Book not found."
        bid = book["BookId"]
        if book_name is not None:
            ok, error = validator.validate_book_name(book_name)
            if not ok:
                return False, error
        if auth is not None:
            ok, error = validator.validate_author(auth)
            if not ok:
                return False, error
        if category is not None:
            ok, error = validator.validate_category(category)
            if not ok:
                return False, error
        if publisher is not None:
            ok, error = validator.validate_publisher(publisher)
            if not ok:
                return False, error
        if publish_time is not None and clean_optional(publish_time) is not None:
            ok, error = validator.validate_date(publish_time)
            if not ok:
                return False, error
        if num_storage is not None:
            ok, error = validator.validate_stock(num_storage)
            if not ok:
                return False, error

        assignments, params = [], []
        if book_name is not None:
            assignments.append("BookName = ?")
            params.append(book_name.strip())
        if auth is not None:
            assignments.append("Auth = ?")
            params.append(auth.strip())
        if category is not None:
            assignments.append("Category = ?")
            params.append(clean_optional(category))
        if publisher is not None:
            assignments.append("Publisher = ?")
            params.append(clean_optional(publisher))
        if publish_time is not None:
            assignments.append("PublishTime = ?")
            params.append(clean_optional(publish_time))
        new_stock = int(str(num_storage).strip()) if num_storage is not None else None
        if not assignments and new_stock is None:
            return False, "No changes were provided."

        error = None
        try:
            with db_manager.transaction() as cur:
                cur.execute("SELECT * FROM book WHERE BookId = ?", (bid,))
                row = cur.fetchone()
                if row is None:
                    error = "Book not found."
                else:
                    row = dict(row)
                    if new_stock is not None:
                        loans = count_active_loans(cur, bid)
                        old_stock = int(row["NumStorage"] or 0)
                        old_avail = int(row["NumCanBorrow"] or 0)
                        booked = int(row["NumBookinged"] or 0)
                        if new_stock + loans < booked:
                            error = "The new stock would be lower than the number of pending reservations."
                        else:
                            new_avail = max(0, min(old_avail + (new_stock - old_stock), new_stock))
                            assignments += ["NumStorage = ?", "NumCanBorrow = ?"]
                            params += [new_stock, new_avail]
                    if error is None:
                        assignments.append("UpdateTime = CURRENT_TIMESTAMP")
                        cur.execute(
                            f"UPDATE book SET {', '.join(assignments)} WHERE BookId = ?",
                            params + [bid],
                        )
        except DatabaseError:
            return False, "Update failed because of a database error."
        if error:
            return False, error
        log_operation("update book", current_actor(), f"id={bid}")
        return True, f"Book {bid} updated successfully."

    def delete_book(self, book_id):
        """Delete a book. Only books with no active loans and no reservations can be deleted."""
        book = self.get_book_by_id(book_id)
        if book is None:
            return False, "Book not found."
        bid = book["BookId"]
        error = None
        try:
            with db_manager.transaction() as cur:
                loans = count_active_loans(cur, bid)
                cur.execute("SELECT NumBookinged FROM book WHERE BookId = ?", (bid,))
                booked_row = cur.fetchone()
                booked = int(booked_row["NumBookinged"] or 0) if booked_row else 0
                if loans > 0:
                    error = f"Cannot delete: {loans} copy(ies) are currently on loan."
                elif booked > 0:
                    error = "Cannot delete: the book has pending reservations."
                else:
                    cur.execute("DELETE FROM user_book WHERE BookId = ?", (bid,))
                    cur.execute("DELETE FROM book WHERE BookId = ?", (bid,))
        except DatabaseError:
            return False, "Deletion failed because of a database error."
        if error:
            return False, error
        log_operation("delete book", current_actor(), f"id={bid}")
        return True, f"Book {bid} has been deleted."

    def get_book_status(self, book_id):
        """Return book details with current borrowers and the reservation queue, or None."""
        book = self.get_book_by_id(book_id)
        if book is None:
            return None
        bid = book["BookId"]
        loans = self._query(
            "SELECT ub.StudentId, u.Name, ub.BorrowTime FROM user_book ub "
            "JOIN user u ON u.StudentId = ub.StudentId "
            "WHERE ub.BookId = ? AND ub.BorrowState = 1 ORDER BY ub.BorrowTime",
            (bid,),
        )
        queue = self._query(
            "SELECT ub.BookingState AS QueuePosition, ub.StudentId, u.Name FROM user_book ub "
            "JOIN user u ON u.StudentId = ub.StudentId "
            "WHERE ub.BookId = ? AND ub.BookingState > 0 ORDER BY ub.BookingState",
            (bid,),
        )
        return {
            "book": book,
            "loans": loans,
            "queue": queue,
            "total_copies": int(book["NumStorage"] or 0) + len(loans),
        }

    def get_low_stock_books(self, threshold=LOW_STOCK_THRESHOLD):
        """Books whose stock quantity is below the threshold."""
        return self._query(
            "SELECT BookName, BookId, NumStorage FROM book WHERE NumStorage < ? ORDER BY NumStorage, BookName",
            (threshold,),
        )

    def import_books(self, path):
        """Import books from JSON or CSV. Existing book IDs are skipped."""
        records, error = read_records(path)
        if records is None:
            return False, error
        added = skipped = 0
        errors = []
        for index, rec in enumerate(records, start=1):
            bid = rec.get("BookId") or rec.get("book_id")
            if bid and self.get_book_by_id(bid):
                skipped += 1
                continue
            stock = rec.get("NumStorage") or rec.get("num_storage") or rec.get("stock") or 0
            ok, message = self.add_book(
                rec.get("BookName") or rec.get("book_name") or rec.get("title"),
                bid,
                rec.get("Auth") or rec.get("author"),
                rec.get("Category") or rec.get("category"),
                rec.get("Publisher") or rec.get("publisher"),
                rec.get("PublishTime") or rec.get("publish_time"),
                stock,
            )
            if ok:
                added += 1
            else:
                errors.append(f"record {index}: {message}")
        summary = f"Imported {added} book(s); skipped {skipped} existing; {len(errors)} error(s)."
        if errors:
            summary += " First errors: " + "; ".join(errors[:3])
        log_operation("import books", current_actor(), f"path={path} added={added}")
        return len(errors) == 0, summary

    def export_books(self, path):
        """Export all book data as JSON."""
        rows = self.get_all_books()
        data = [{field: row.get(field) for field in BOOK_EXPORT_FIELDS} for row in rows]
        log_operation("export books", current_actor(), f"path={path}")
        return write_json(path, data)


book_service = BookService()
