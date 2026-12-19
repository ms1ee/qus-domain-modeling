"""Book catalogue management: CRUD, multi-condition search and inventory fields."""
from services.auth_service import auth_service
from utils.database import DatabaseError, db_manager
from utils.logger import log_operation
from utils.validators import validator

BOOK_COLUMNS = ("BookName, BookId, Auth, Category, Publisher, PublishTime, "
                "NumStorage, NumCanBorrow, NumBookinged, CreateTime, UpdateTime")


def _escape_like(text):
    return text.replace("\\", "\\\\").replace("%", "\\%").replace("_", "\\_")


class BookService:
    def add_book(self, book_name, book_id, auth, category=None, publisher=None,
                 publish_time=None, num_storage=0):
        """Add a book with all 7 attributes. Returns (bool success, str message)."""
        name = validator.clean(book_name)
        bid = validator.clean(book_id)
        author = validator.clean(auth)
        cat = validator.clean(category) or None
        pub = validator.clean(publisher) or None
        pdate = validator.clean(publish_time) or None
        qty_text = validator.clean(num_storage) if num_storage is not None else "0"
        checks = [
            validator.validate_book_id(bid),
            validator.validate_book_name(name),
            validator.validate_author(author),
            validator.validate_quantity(qty_text),
        ]
        if cat is not None:
            checks.append(validator.validate_category(cat))
        if pub is not None:
            checks.append(validator.validate_publisher(pub))
        if pdate is not None:
            checks.append(validator.validate_date(pdate))
        for ok, msg in checks:
            if not ok:
                return False, msg
        qty = int(qty_text)
        try:
            with db_manager.transaction() as conn:
                if conn.execute("SELECT 1 FROM book WHERE BookId = ?", (bid,)).fetchone() is not None:
                    return False, f"Book ID '{bid}' already exists."
                conn.execute(
                    "INSERT INTO book (BookName, BookId, Auth, Category, Publisher, PublishTime, "
                    "NumStorage, NumCanBorrow, NumBookinged) VALUES (?, ?, ?, ?, ?, ?, ?, ?, 0)",
                    (name, bid, author, cat, pub, pdate, qty, qty))
        except DatabaseError as exc:
            return False, str(exc)
        log_operation("ADD_BOOK", auth_service.actor(), f"book {bid} '{name}' added (stock {qty})")
        return True, f"Book '{name}' (ID: {bid}) added successfully."

    def get_book_by_id(self, book_id):
        try:
            rows = db_manager.execute_query(
                f"SELECT {BOOK_COLUMNS} FROM book WHERE BookId = ?", (validator.clean(book_id),))
        except DatabaseError:
            return None
        return rows[0] if rows else None

    def get_all_books(self):
        try:
            return db_manager.execute_query(f"SELECT {BOOK_COLUMNS} FROM book ORDER BY BookName, BookId")
        except DatabaseError:
            return []

    def search_books(self, title=None, author=None, category=None, book_id=None, publisher=None):
        """Multi-condition search. Title is a fuzzy (partial) match; other fields are exact."""
        conditions, params = [], []
        keyword = validator.clean(title)
        if keyword:
            conditions.append("BookName LIKE ? ESCAPE '\\'")
            params.append(f"%{_escape_like(keyword)}%")
        for column, value in (("Auth", author), ("Category", category),
                              ("BookId", book_id), ("Publisher", publisher)):
            text = validator.clean(value)
            if text:
                conditions.append(f"{column} = ?")
                params.append(text)
        sql = f"SELECT {BOOK_COLUMNS} FROM book"
        if conditions:
            sql += " WHERE " + " AND ".join(conditions)
        sql += " ORDER BY BookName, BookId"
        try:
            return db_manager.execute_query(sql, params)
        except DatabaseError:
            return []

    def update_book(self, book_id, book_name=None, auth=None, category=None, publisher=None,
                    publish_time=None, num_storage=None):
        """Update book attributes. None means 'keep'; '' clears an optional field.
        Changing num_storage keeps the on-loan count and reservation constraints consistent."""
        bid = validator.clean(book_id)
        ok, msg = validator.validate_book_id(bid)
        if not ok:
            return False, msg
        assignments, params = [], []
        if book_name is not None and validator.clean(book_name):
            name = validator.clean(book_name)
            ok, msg = validator.validate_book_name(name)
            if not ok:
                return False, msg
            assignments.append("BookName = ?")
            params.append(name)
        if auth is not None and validator.clean(auth):
            author = validator.clean(auth)
            ok, msg = validator.validate_author(author)
            if not ok:
                return False, msg
            assignments.append("Auth = ?")
            params.append(author)
        if category is not None:
            cat = validator.clean(category)
            if cat:
                ok, msg = validator.validate_category(cat)
                if not ok:
                    return False, msg
            assignments.append("Category = ?")
            params.append(cat or None)
        if publisher is not None:
            pub = validator.clean(publisher)
            if pub:
                ok, msg = validator.validate_publisher(pub)
                if not ok:
                    return False, msg
            assignments.append("Publisher = ?")
            params.append(pub or None)
        if publish_time is not None:
            pdate = validator.clean(publish_time)
            if pdate:
                ok, msg = validator.validate_date(pdate)
                if not ok:
                    return False, msg
            assignments.append("PublishTime = ?")
            params.append(pdate or None)
        new_storage = None
        if num_storage is not None and validator.clean(num_storage):
            qty_text = validator.clean(num_storage)
            ok, msg = validator.validate_quantity(qty_text)
            if not ok:
                return False, msg
            new_storage = int(qty_text)
        if not assignments and new_storage is None:
            return False, "No changes were provided."
        try:
            with db_manager.transaction() as conn:
                row = conn.execute(
                    "SELECT NumStorage, NumCanBorrow, NumBookinged FROM book WHERE BookId = ?", (bid,)).fetchone()
                if row is None:
                    return False, "Book not found."
                if new_storage is not None:
                    on_loan = row["NumStorage"] - row["NumCanBorrow"]
                    if new_storage < on_loan:
                        return False, f"Stock cannot be lower than the {on_loan} copies currently on loan."
                    if new_storage < row["NumBookinged"]:
                        return False, f"Stock cannot be lower than the {row['NumBookinged']} pending reservations."
                    assignments += ["NumStorage = ?", "NumCanBorrow = ?"]
                    params += [new_storage, new_storage - on_loan]
                params.append(bid)
                conn.execute(f"UPDATE book SET {', '.join(assignments)} WHERE BookId = ?", tuple(params))
        except DatabaseError as exc:
            return False, str(exc)
        log_operation("UPDATE_BOOK", auth_service.actor(), f"book {bid} modified")
        return True, f"Book '{bid}' updated successfully."

    def delete_book(self, book_id):
        """Delete a book that has no circulation records. Confirmation is handled by the menu."""
        bid = validator.clean(book_id)
        try:
            with db_manager.transaction() as conn:
                if conn.execute("SELECT 1 FROM book WHERE BookId = ?", (bid,)).fetchone() is None:
                    return False, "Book not found."
                records = conn.execute(
                    "SELECT COUNT(*) AS c FROM user_book WHERE BookId = ?", (bid,)).fetchone()["c"]
                if records > 0:
                    return False, "Cannot delete: this book has circulation records."
                conn.execute("DELETE FROM book WHERE BookId = ?", (bid,))
        except DatabaseError as exc:
            return False, str(exc)
        log_operation("DELETE_BOOK", auth_service.actor(), f"book {bid} deleted")
        return True, f"Book '{bid}' has been deleted."


book_service = BookService()
