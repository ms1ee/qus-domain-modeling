"""Book information management: CRUD, validation and multi-condition search."""
from models.entities import Book
from services.auth_service import auth_service
from utils.database import db_manager, fetch_one, DatabaseError
from utils.logger import log_operation
from utils.validators import validator

DB_ERROR_MSG = "A database error occurred. Please try again (details were logged)."
UPDATABLE_FIELDS = {
    "book_name": "bookName",
    "author": "author",
    "category": "category",
    "publisher": "publisher",
    "publish_time": "publishTime",
    "num_storage": "numStorage",
}


def _clean(value):
    return None if value is None else str(value).strip()


def _escape_like(text):
    return text.replace("\\", "\\\\").replace("%", "\\%").replace("_", "\\_")


class BookService:
    def get_book_by_id(self, book_id):
        bid = _clean(book_id)
        if not bid:
            return None
        try:
            rows = db_manager.execute_query("SELECT * FROM book WHERE BookId = ?", (bid,))
        except DatabaseError:
            return None
        return Book.from_row(rows[0]) if rows else None

    def get_all_books(self):
        try:
            rows = db_manager.execute_query("SELECT * FROM book ORDER BY BookName, BookId")
        except DatabaseError:
            return []
        return [Book.from_row(r) for r in rows]

    def count_books(self):
        try:
            return int(db_manager.execute_query("SELECT COUNT(*) AS c FROM book")[0]["c"])
        except DatabaseError:
            return 0

    def _normalize(self, book_name, book_id, auth, category, publisher, publish_time, num_storage):
        """Validate and normalise book fields. Returns (ok, message, data)."""
        bn = _clean(book_name)
        bid = _clean(book_id)
        au = _clean(auth)
        cat = _clean(category) or None
        pub = _clean(publisher) or None
        pt = _clean(publish_time) or None
        ns = "0" if num_storage is None or _clean(num_storage) == "" else _clean(num_storage)
        checks = [
            validator.validate_book_name(bn),
            validator.validate_book_id(bid),
            validator.validate_author(au),
            validator.validate_category(cat),
            validator.validate_publisher(pub),
            validator.validate_quantity(ns),
        ]
        if pt is not None:
            checks.append(validator.validate_date(pt))
        for ok, msg in checks:
            if not ok:
                return False, msg, None
        data = {
            "bookName": bn,
            "bookId": bid,
            "author": au,
            "category": cat,
            "publisher": pub,
            "publishTime": pt,
            "numStorage": int(ns),
        }
        return True, "", data

    def add_book(self, book_name, book_id, auth, category=None, publisher=None,
                 publish_time=None, num_storage=0):
        """Add a book with all fields. Returns (success, message)."""
        ok, msg, d = self._normalize(book_name, book_id, auth, category, publisher,
                                     publish_time, num_storage)
        if not ok:
            return False, msg
        if self.get_book_by_id(d["bookId"]) is not None:
            return False, f"Book ID {d['bookId']} already exists."
        try:
            db_manager.execute_update(
                "INSERT INTO book (BookName, BookId, Auth, Category, Publisher, PublishTime, "
                "NumStorage, NumCanBorrow, NumBookinged) VALUES (?, ?, ?, ?, ?, ?, ?, ?, 0)",
                (d["bookName"], d["bookId"], d["author"], d["category"], d["publisher"],
                 d["publishTime"], d["numStorage"], d["numStorage"]),
            )
        except DatabaseError:
            return False, "Failed to add the book (details were logged)."
        log_operation("ADD_BOOK", auth_service.actor_id(), f"book_id={d['bookId']} title={d['bookName']}")
        return True, (f"Book '{d['bookName']}' (ID: {d['bookId']}) added successfully "
                      f"with {d['numStorage']} copies.")

    def update_book(self, book_id, **changes):
        """Update book fields. Book ID cannot be changed. Returns (success, message)."""
        bid = _clean(book_id)
        unknown = [k for k in changes if k not in UPDATABLE_FIELDS]
        if unknown:
            return False, f"Unsupported field(s): {', '.join(unknown)}"
        current = self.get_book_by_id(bid)
        if current is None:
            return False, "Book not found."
        merged = {
            "bookName": current.bookName,
            "author": current.author,
            "category": current.category,
            "publisher": current.publisher,
            "publishTime": current.publishTime,
            "numStorage": current.numStorage,
        }
        for key, value in changes.items():
            merged[UPDATABLE_FIELDS[key]] = value
        ok, msg, d = self._normalize(merged["bookName"], bid, merged["author"], merged["category"],
                                     merged["publisher"], merged["publishTime"], merged["numStorage"])
        if not ok:
            return False, msg
        try:
            with db_manager.transaction() as conn:
                row = fetch_one(conn, "SELECT * FROM book WHERE BookId = ?", (bid,))
                if row is None:
                    return False, "Book not found."
                borrowed = row["NumStorage"] - row["NumCanBorrow"]
                if d["numStorage"] < borrowed:
                    return False, f"Stock cannot be lower than the {borrowed} copies currently on loan."
                if d["numStorage"] < row["NumBookinged"]:
                    return False, f"Stock cannot be lower than the {row['NumBookinged']} queued reservations."
                new_available = d["numStorage"] - borrowed
                conn.execute(
                    "UPDATE book SET BookName = ?, Auth = ?, Category = ?, Publisher = ?, "
                    "PublishTime = ?, NumStorage = ?, NumCanBorrow = ? WHERE BookId = ?",
                    (d["bookName"], d["author"], d["category"], d["publisher"], d["publishTime"],
                     d["numStorage"], new_available, bid),
                )
        except DatabaseError:
            return False, DB_ERROR_MSG
        log_operation("UPDATE_BOOK", auth_service.actor_id(), f"book_id={bid} fields={sorted(changes)}")
        return True, f"Book {bid} updated successfully."

    def delete_book(self, book_id):
        """Delete a book that has no circulation records. Returns (success, message)."""
        bid = _clean(book_id)
        try:
            with db_manager.transaction() as conn:
                row = fetch_one(conn, "SELECT * FROM book WHERE BookId = ?", (bid,))
                if row is None:
                    return False, "Book not found."
                records = fetch_one(conn, "SELECT COUNT(*) AS c FROM user_book WHERE BookId = ?", (bid,))["c"]
                if records:
                    return False, "This book has circulation records and cannot be deleted."
                conn.execute("DELETE FROM book WHERE BookId = ?", (bid,))
        except DatabaseError:
            return False, DB_ERROR_MSG
        log_operation("DELETE_BOOK", auth_service.actor_id(), f"book_id={bid}")
        return True, f"Book {bid} has been deleted."

    def search_books(self, title=None, author=None, category=None, book_id=None, publisher=None):
        """Multi-condition search (conditions are combined with AND).

        title: fuzzy partial match; author/category/book_id/publisher: exact match.
        """
        clauses, params = [], []
        t = _clean(title)
        if t:
            clauses.append("BookName LIKE ? ESCAPE '\\'")
            params.append("%" + _escape_like(t) + "%")
        a = _clean(author)
        if a:
            clauses.append("Auth = ?")
            params.append(a)
        c = _clean(category)
        if c:
            clauses.append("Category = ?")
            params.append(c)
        b = _clean(book_id)
        if b:
            clauses.append("BookId = ?")
            params.append(b)
        p = _clean(publisher)
        if p:
            clauses.append("Publisher = ?")
            params.append(p)
        sql = "SELECT * FROM book"
        if clauses:
            sql += " WHERE " + " AND ".join(clauses)
        sql += " ORDER BY BookName, BookId"
        try:
            rows = db_manager.execute_query(sql, params)
        except DatabaseError:
            return []
        return [Book.from_row(r) for r in rows]


book_service = BookService()
