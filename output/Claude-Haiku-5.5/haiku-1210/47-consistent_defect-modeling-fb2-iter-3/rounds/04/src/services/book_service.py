"""Book management: CRUD, multi-condition search and inventory helpers."""
from models.book import Book
from services.auth_service import operator_id
from utils.database import DatabaseError, db_manager
from utils.logger import log_operation
from utils.validators import clean_text, validator


class BookService:
    """Book information management. Permission checks are done by the menus."""

    # ----- queries ---------------------------------------------------
    def get_book_by_id(self, book_id):
        bid = clean_text(book_id)
        if not bid:
            return None
        try:
            rows = db_manager.execute_query("SELECT * FROM book WHERE BookId = ?", (bid,))
        except DatabaseError:
            return None
        return Book.from_row(rows[0]) if rows else None

    def get_all_books(self):
        try:
            rows = db_manager.execute_query("SELECT * FROM book ORDER BY BookId")
        except DatabaseError:
            return []
        return [Book.from_row(row) for row in rows]

    def search_books(self, title=None, author=None, category=None, publisher=None, book_id=None):
        """Multi-condition search. Conditions are combined with AND.

        title: fuzzy (partial) match; author/category/publisher/book_id: exact match.
        """
        conditions, params = [], []
        if clean_text(title):
            conditions.append("BookName LIKE ?")
            params.append(f"%{clean_text(title)}%")
        if clean_text(author):
            conditions.append("Auth = ?")
            params.append(clean_text(author))
        if clean_text(category):
            conditions.append("Category = ?")
            params.append(clean_text(category))
        if clean_text(publisher):
            conditions.append("Publisher = ?")
            params.append(clean_text(publisher))
        if clean_text(book_id):
            conditions.append("BookId = ?")
            params.append(clean_text(book_id))
        if not conditions:
            return []
        sql = "SELECT * FROM book WHERE " + " AND ".join(conditions) + " ORDER BY BookName"
        try:
            rows = db_manager.execute_query(sql, params)
        except DatabaseError:
            return []
        return [Book.from_row(row) for row in rows]

    def search_by_title(self, keyword):
        return self.search_books(title=keyword)

    def search_by_author(self, author):
        return self.search_books(author=author)

    def search_by_category(self, category):
        return self.search_books(category=category)

    def search_by_publisher(self, publisher):
        return self.search_books(publisher=publisher)

    def get_low_stock_books(self, threshold):
        try:
            rows = db_manager.execute_query(
                "SELECT * FROM book WHERE NumStorage < ? ORDER BY NumStorage, BookName",
                (int(threshold),),
            )
        except DatabaseError:
            return []
        return [Book.from_row(row) for row in rows]

    # ----- commands --------------------------------------------------
    def _validate_fields(self, name, bid, author, category, publisher, publish_time, stock):
        checks = (
            validator.validate_book_name(name),
            validator.validate_book_id(bid),
            validator.validate_author(author),
            validator.validate_category(category),
            validator.validate_publisher(publisher),
            validator.validate_optional_date(publish_time),
            validator.validate_stock(stock),
        )
        for ok, msg in checks:
            if not ok:
                return False, msg
        return True, ""

    def add_book(self, book_name, book_id, auth, category=None, publisher=None,
                 publish_time=None, num_storage=0):
        """Add a book. Returns (success, message)."""
        name = clean_text(book_name)
        bid = clean_text(book_id)
        author = clean_text(auth)
        cat = clean_text(category) or None
        pub = clean_text(publisher) or None
        ptime = clean_text(publish_time) or None
        stock = "0" if num_storage in (None, "") else clean_text(num_storage)
        ok, msg = self._validate_fields(name, bid, author, cat, pub, ptime, stock)
        if not ok:
            return False, msg
        stock_int = int(stock)
        if self.get_book_by_id(bid) is not None:
            return False, f"Book ID '{bid}' already exists."
        try:
            db_manager.execute_update(
                "INSERT INTO book (BookName, BookId, Auth, Category, Publisher, PublishTime, "
                "NumStorage, NumCanBorrow, NumBookinged) VALUES (?, ?, ?, ?, ?, ?, ?, ?, 0)",
                (name, bid, author, cat, pub, ptime, stock_int, stock_int),
            )
        except DatabaseError:
            return False, "Failed to add the book due to a database error."
        log_operation("add book", operator_id(), f"book_id={bid}, title={name}, stock={stock_int}")
        return True, f"Book '{name}' (ID: {bid}) added successfully with {stock_int} copies."

    def update_book(self, book_id, **changes):
        """Update fields. Allowed keys: book_name, auth, category, publisher,
        publish_time, num_storage. Returns (success, message)."""
        bid = clean_text(book_id)
        if self.get_book_by_id(bid) is None:
            return False, f"Book ID '{bid}' not found."
        rules = {
            "book_name": ("BookName", validator.validate_book_name, clean_text),
            "auth": ("Auth", validator.validate_author, clean_text),
            "category": ("Category", validator.validate_category, lambda v: clean_text(v) or None),
            "publisher": ("Publisher", validator.validate_publisher, lambda v: clean_text(v) or None),
            "publish_time": ("PublishTime", validator.validate_optional_date, lambda v: clean_text(v) or None),
            "num_storage": ("NumStorage", validator.validate_stock, lambda v: int(clean_text(v))),
        }
        assignments, params = [], []
        for key, value in changes.items():
            if key not in rules:
                return False, f"Unknown field: {key}"
            column, validate_fn, convert = rules[key]
            ok, msg = validate_fn(value)
            if not ok:
                return False, msg
            converted = convert(value)
            if key == "num_storage":
                # Keep available copies equal to the stock on shelf.
                assignments.extend(["NumStorage = ?", "NumCanBorrow = ?"])
                params.extend([converted, converted])
            else:
                assignments.append(f"{column} = ?")
                params.append(converted)
        if not assignments:
            return False, "No changes were provided."
        params.append(bid)
        try:
            db_manager.execute_update(
                "UPDATE book SET " + ", ".join(assignments) + " WHERE BookId = ?", params
            )
        except DatabaseError:
            return False, "Update failed due to a database error."
        log_operation("update book", operator_id(), f"book_id={bid}, fields={sorted(changes)}")
        return True, f"Book '{bid}' updated successfully."

    def delete_book(self, book_id):
        """Delete a book that has no circulation records. Returns (success, message)."""
        bid = clean_text(book_id)
        book = self.get_book_by_id(bid)
        if book is None:
            return False, f"Book ID '{bid}' not found."
        result = (False, "Deletion failed.")
        try:
            with db_manager.transaction() as conn:
                count = db_manager.fetch_all(
                    conn, "SELECT COUNT(*) AS cnt FROM user_book WHERE BookId = ?", (bid,)
                )[0]["cnt"]
                if count:
                    result = (False, "This book has circulation records and cannot be deleted.")
                else:
                    db_manager.run(conn, "DELETE FROM book WHERE BookId = ?", (bid,))
                    result = (True, f"Book '{book.book_name}' (ID: {bid}) has been deleted.")
        except DatabaseError:
            return False, "Deletion failed due to a database error."
        if result[0]:
            log_operation("delete book", operator_id(), f"book_id={bid}, title={book.book_name}")
        return result

    def adjust_inventory(self, conn, book_id, stock_delta=0, booked_delta=0):
        """Adjust stock, available copies and reservation count inside a transaction.

        stock_delta changes both NumStorage and NumCanBorrow; booked_delta changes NumBookinged.
        """
        db_manager.run(
            conn,
            "UPDATE book SET NumStorage = NumStorage + ?, NumCanBorrow = NumCanBorrow + ?, "
            "NumBookinged = NumBookinged + ? WHERE BookId = ?",
            (stock_delta, stock_delta, booked_delta, book_id),
        )


book_service = BookService()
