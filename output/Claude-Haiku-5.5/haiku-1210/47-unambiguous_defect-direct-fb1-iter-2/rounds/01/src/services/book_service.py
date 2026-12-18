"""Book catalogue management: CRUD operations, search and inventory summaries."""
from services.auth_service import auth_service
from utils.database import BusinessRuleError, db_manager
from utils.logger import log_operation
from utils.validators import validator

ALLOWED_UPDATE_FIELDS = {
    "book_name": "BookName",
    "auth": "Auth",
    "category": "Category",
    "publisher": "Publisher",
    "publish_time": "PublishTime",
    "num_storage": "NumStorage",
}

OPTIONAL_TEXT_FIELDS = ("category", "publisher", "publish_time")


def _clean(value):
    return "" if value is None else str(value).strip()


def _field_validators():
    return {
        "book_name": validator.validate_book_name,
        "auth": validator.validate_author,
        "category": validator.validate_category,
        "publisher": validator.validate_publisher,
        "publish_time": validator.validate_optional_date,
        "num_storage": validator.validate_non_negative_int,
    }


class BookService:
    def add_book(self, book_name, book_id, auth, category=None, publisher=None, publish_time=None, num_storage=0):
        book_name = _clean(book_name)
        book_id = _clean(book_id)
        auth = _clean(auth)
        category = _clean(category)
        publisher = _clean(publisher)
        publish_time = _clean(publish_time)
        stock_text = _clean(num_storage) or "0"

        checks = (
            validator.validate_book_name(book_name),
            validator.validate_book_id(book_id),
            validator.validate_author(auth),
            validator.validate_category(category),
            validator.validate_publisher(publisher),
            validator.validate_optional_date(publish_time),
            validator.validate_non_negative_int(stock_text),
        )
        for ok, message in checks:
            if not ok:
                return False, message

        if self.get_book_by_id(book_id) is not None:
            return False, f"Book ID '{book_id}' already exists. Use the update function to modify it."

        stock = int(stock_text)
        rows = db_manager.execute_update(
            "INSERT INTO book (BookName, BookId, Auth, Category, Publisher, PublishTime, "
            "NumStorage, NumCanBorrow, NumBookinged) VALUES (?, ?, ?, ?, ?, ?, ?, ?, 0)",
            (book_name, book_id, auth, category or None, publisher or None,
             publish_time or None, stock, stock),
        )
        if rows != 1:
            return False, "Failed to save the book. Please try again."
        log_operation("ADD_BOOK", auth_service.current_actor(), f"book={book_id} copies={stock}")
        return True, f"Book '{book_name}' (ID: {book_id}) added successfully with {stock} copies."

    def get_book_by_id(self, book_id):
        rows = db_manager.execute_query("SELECT * FROM book WHERE BookId = ?", (_clean(book_id),))
        return rows[0] if rows else None

    def get_all_books(self):
        return db_manager.execute_query("SELECT * FROM book ORDER BY BookName, BookId")

    def count_books(self):
        rows = db_manager.execute_query("SELECT COUNT(*) AS cnt FROM book")
        return rows[0]["cnt"] if rows else 0

    def search_by_title(self, keyword):
        """Fuzzy match: returns every book whose title contains the keyword."""
        keyword = _clean(keyword)
        if not keyword:
            return []
        escaped = keyword.replace("\\", "\\\\").replace("%", "\\%").replace("_", "\\_")
        return db_manager.execute_query(
            "SELECT * FROM book WHERE BookName LIKE ? ESCAPE '\\' ORDER BY BookName",
            (f"%{escaped}%",),
        )

    def search_by_author(self, author):
        return db_manager.execute_query("SELECT * FROM book WHERE Auth = ? ORDER BY BookName", (_clean(author),))

    def search_by_category(self, category):
        return db_manager.execute_query("SELECT * FROM book WHERE Category = ? ORDER BY BookName", (_clean(category),))

    def search_by_publisher(self, publisher):
        return db_manager.execute_query("SELECT * FROM book WHERE Publisher = ? ORDER BY BookName", (_clean(publisher),))

    def search_by_book_id(self, book_id):
        """Exact match: returns the unique book (or an empty list)."""
        book = self.get_book_by_id(book_id)
        return [book] if book else []

    def update_book(self, book_id, **fields):
        book_id = _clean(book_id)
        if self.get_book_by_id(book_id) is None:
            return False, "Book not found."
        if not fields:
            return False, "No changes were provided."
        unknown = [key for key in fields if key not in ALLOWED_UPDATE_FIELDS]
        if unknown:
            return False, f"Unsupported field(s): {', '.join(unknown)}."

        validators = _field_validators()
        cleaned = {}
        for key, value in fields.items():
            text = _clean(value)
            ok, message = validators[key](text)
            if not ok:
                return False, message
            cleaned[key] = text

        def work(tx):
            rows = tx.query("SELECT * FROM book WHERE BookId = ?", (book_id,))
            if not rows:
                raise BusinessRuleError("Book not found.")
            row = rows[0]
            assignments, params = [], []
            for key, text in cleaned.items():
                if key == "num_storage":
                    continue
                column = ALLOWED_UPDATE_FIELDS[key]
                value = None if (key in OPTIONAL_TEXT_FIELDS and text == "") else text
                assignments.append(f"{column} = ?")
                params.append(value)
            if "num_storage" in cleaned:
                new_total = int(cleaned["num_storage"])
                old_total = int(row["NumStorage"] or 0)
                available = int(row["NumCanBorrow"] or 0)
                reserved = int(row["NumBookinged"] or 0)
                on_loan = old_total - available
                if new_total < on_loan:
                    raise BusinessRuleError(
                        f"Stock cannot be lower than the {on_loan} copies currently on loan."
                    )
                if new_total < reserved:
                    raise BusinessRuleError(
                        f"Stock cannot be lower than the {reserved} pending reservation(s)."
                    )
                assignments.append("NumStorage = ?")
                params.append(new_total)
                assignments.append("NumCanBorrow = ?")
                params.append(available + new_total - old_total)
            if not assignments:
                return True
            assignments.append("UpdateTime = CURRENT_TIMESTAMP")
            tx.execute(
                f"UPDATE book SET {', '.join(assignments)} WHERE BookId = ?",
                tuple(params) + (book_id,),
            )
            return True

        ok, result = db_manager.run_transaction(work)
        if not ok:
            return False, result
        log_operation("UPDATE_BOOK", auth_service.current_actor(), f"book={book_id} fields={sorted(cleaned)}")
        return True, "Book information updated successfully."

    def delete_book(self, book_id):
        """Delete a book. Refused while any loan or reservation is active."""
        book_id = _clean(book_id)

        def work(tx):
            rows = tx.query("SELECT BookName FROM book WHERE BookId = ?", (book_id,))
            if not rows:
                raise BusinessRuleError("Book not found.")
            pending = tx.query(
                "SELECT COUNT(*) AS cnt FROM user_book WHERE BookId = ? AND (BorrowState = 1 OR BookingState > 0)",
                (book_id,),
            )
            if pending and pending[0]["cnt"]:
                raise BusinessRuleError(
                    f"Cannot delete: {pending[0]['cnt']} active loan(s) or reservation(s) exist for this book."
                )
            tx.execute("DELETE FROM user_book WHERE BookId = ?", (book_id,))
            tx.execute("DELETE FROM book WHERE BookId = ?", (book_id,))
            return rows[0]["BookName"]

        ok, result = db_manager.run_transaction(work)
        if not ok:
            return False, result
        log_operation("DELETE_BOOK", auth_service.current_actor(), f"book={book_id}")
        return True, f"Book '{result}' (ID: {book_id}) has been deleted."

    def get_inventory_summary(self, book):
        """Return total, available, on-loan and reserved counts for a book row."""
        total = int(book.get("NumStorage") or 0)
        available = int(book.get("NumCanBorrow") or 0)
        return {
            "total": total,
            "available": available,
            "on_loan": total - available,
            "reserved": int(book.get("NumBookinged") or 0),
        }

    def get_low_stock_books(self, threshold=3):
        return db_manager.execute_query(
            "SELECT BookName, BookId, NumStorage FROM book WHERE NumStorage < ? ORDER BY NumStorage, BookName",
            (threshold,),
        )


book_service = BookService()
