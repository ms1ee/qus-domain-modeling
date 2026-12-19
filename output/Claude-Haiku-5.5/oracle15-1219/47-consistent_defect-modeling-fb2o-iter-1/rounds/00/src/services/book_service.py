"""Book catalogue management service."""
from models.entities import Book
from utils.database import db_manager, db_safe
from utils.logger import get_current_operator, log_operation
from utils.validators import validator


def _clean(value):
    if value is None:
        return None
    value = str(value).strip()
    return value if value else None


class BookService:
    """CRUD, multi-condition search and inventory maintenance for books."""

    @db_safe(kind="msg")
    def add_book(self, book_name, book_id, auth, category=None, publisher=None,
                 publish_time=None, num_storage=0):
        name = (book_name or "").strip()
        bid = (book_id or "").strip()
        author = (auth or "").strip()
        category = _clean(category)
        publisher = _clean(publisher)
        publish_time = _clean(publish_time)

        ok, err = validator.validate_book_name(name)
        if not ok:
            return False, err
        ok, err = validator.validate_book_id(bid)
        if not ok:
            return False, err
        ok, err = validator.validate_author(author)
        if not ok:
            return False, err
        ok, err = validator.validate_category(category or "")
        if not ok:
            return False, err
        ok, err = validator.validate_publisher(publisher or "")
        if not ok:
            return False, err
        if publish_time is not None:
            ok, err = validator.validate_date(publish_time)
            if not ok:
                return False, err
        ok, err = validator.validate_stock(num_storage)
        if not ok:
            return False, err
        stock = int(str(num_storage).strip())

        if self.get_book_by_id(bid) is not None:
            return False, f"A book with ID '{bid}' already exists."
        db_manager.execute_update(
            "INSERT INTO book (BookName, BookId, Auth, Category, Publisher, PublishTime, "
            "NumStorage, NumCanBorrow, NumBookinged) VALUES (?, ?, ?, ?, ?, ?, ?, ?, 0)",
            (name, bid, author, category, publisher, publish_time, stock, stock))
        log_operation("BOOK_ADD", get_current_operator(),
                      f"added book {bid} '{name}' stock={stock}")
        return True, f"Book '{name}' (ID: {bid}) added successfully with {stock} copies."

    @db_safe(kind="none")
    def get_book_by_id(self, book_id):
        """Return the unique Book with the given ID, or None."""
        bid = (book_id or "").strip()
        if not bid:
            return None
        rows = db_manager.execute_query("SELECT * FROM book WHERE BookId = ?", (bid,))
        return Book.from_row(rows[0]) if rows else None

    @db_safe(kind="list")
    def get_all_books(self):
        rows = db_manager.execute_query("SELECT * FROM book ORDER BY BookName, BookId")
        return [Book.from_row(r) for r in rows]

    @db_safe(kind="msg")
    def update_book(self, book_id, book_name=None, auth=None, category=None, publisher=None,
                    publish_time=None, num_storage=None):
        """Update book fields. None means unchanged; "" clears optional fields."""
        bid = (book_id or "").strip()
        with db_manager.transaction() as conn:
            row = conn.execute("SELECT * FROM book WHERE BookId = ?", (bid,)).fetchone()
            if row is None:
                return False, "Book not found."
            changes = {}
            if book_name is not None:
                value = book_name.strip()
                ok, err = validator.validate_book_name(value)
                if not ok:
                    return False, err
                changes["BookName"] = value
            if auth is not None:
                value = auth.strip()
                ok, err = validator.validate_author(value)
                if not ok:
                    return False, err
                changes["Auth"] = value
            if category is not None:
                value = category.strip()
                ok, err = validator.validate_category(value)
                if not ok:
                    return False, err
                changes["Category"] = value or None
            if publisher is not None:
                value = publisher.strip()
                ok, err = validator.validate_publisher(value)
                if not ok:
                    return False, err
                changes["Publisher"] = value or None
            if publish_time is not None:
                value = publish_time.strip()
                if value:
                    ok, err = validator.validate_date(value)
                    if not ok:
                        return False, err
                changes["PublishTime"] = value or None
            if num_storage is not None:
                ok, err = validator.validate_stock(num_storage)
                if not ok:
                    return False, err
                new_storage = int(str(num_storage).strip())
                on_loan = row["NumStorage"] - row["NumCanBorrow"]
                if new_storage < on_loan:
                    return False, (f"Stock cannot be lower than the {on_loan} copies "
                                   "currently on loan.")
                if new_storage < row["NumBookinged"]:
                    return False, "Stock cannot be lower than the number of reservations."
                changes["NumStorage"] = new_storage
                changes["NumCanBorrow"] = new_storage - on_loan
            if not changes:
                return False, "No changes were made."
            set_clause = ", ".join(f"{column} = ?" for column in changes)
            conn.execute(
                f"UPDATE book SET {set_clause}, UpdateTime = CURRENT_TIMESTAMP WHERE BookId = ?",
                (*changes.values(), bid))
        log_operation("BOOK_UPDATE", get_current_operator(),
                      f"updated book {bid}: {', '.join(changes.keys())}")
        return True, "Book information updated successfully. Changes are saved."

    @db_safe(kind="msg")
    def delete_book(self, book_id):
        """Delete a book only if it has no circulation records."""
        bid = (book_id or "").strip()
        with db_manager.transaction() as conn:
            exists = conn.execute("SELECT BookName FROM book WHERE BookId = ?", (bid,)).fetchone()
            if exists is None:
                return False, "Book not found."
            records = conn.execute(
                "SELECT COUNT(*) FROM user_book WHERE BookId = ?", (bid,)).fetchone()[0]
            if records:
                return False, ("Cannot delete: this book has circulation records "
                               f"({records}).")
            conn.execute("DELETE FROM book WHERE BookId = ?", (bid,))
        log_operation("BOOK_DELETE", get_current_operator(), f"deleted book {bid}")
        return True, f"Book '{bid}' has been deleted."

    @db_safe(kind="list")
    def search_books(self, title=None, author=None, category=None, publisher=None):
        """Multi-condition search: title is fuzzy; other conditions are exact matches."""
        conditions, params = [], []
        if title and title.strip():
            conditions.append("BookName LIKE ?")
            params.append(f"%{title.strip()}%")
        if author and author.strip():
            conditions.append("Auth = ?")
            params.append(author.strip())
        if category and category.strip():
            conditions.append("Category = ?")
            params.append(category.strip())
        if publisher and publisher.strip():
            conditions.append("Publisher = ?")
            params.append(publisher.strip())
        sql = "SELECT * FROM book"
        if conditions:
            sql += " WHERE " + " AND ".join(conditions)
        sql += " ORDER BY BookName, BookId"
        return [Book.from_row(r) for r in db_manager.execute_query(sql, params)]

    def search_by_title(self, keyword):
        return self.search_books(title=keyword)

    def search_by_author(self, author):
        return self.search_books(author=author)

    def search_by_category(self, category):
        return self.search_books(category=category)

    def search_by_publisher(self, publisher):
        return self.search_books(publisher=publisher)

    def search_by_book_id(self, book_id):
        book = self.get_book_by_id(book_id)
        return [book] if book else []


book_service = BookService()
