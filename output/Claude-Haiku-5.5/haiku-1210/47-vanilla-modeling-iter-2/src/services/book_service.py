"""Book information management: CRUD, multi-condition search and stock adjustments."""
from services.auth_service import auth_service
from services.errors import BusinessError
from models.entities import Book
from utils.database import DatabaseError, db_manager
from utils.logger import log_error, log_operation
from utils.validators import validator


def _opt(value):
    text = "" if value is None else str(value).strip()
    return text if text else None


def _actor():
    user = auth_service.current_user
    return user.student_id if user else "system"


class BookService:
    def add_book(self, book_name, book_id, auth, category=None, publisher=None, publish_time=None, num_storage=0):
        for ok, err in (
            validator.validate_book_title(book_name),
            validator.validate_book_id(book_id),
            validator.validate_author(auth),
            validator.validate_category(category),
            validator.validate_publisher(publisher),
        ):
            if not ok:
                return False, err

        if _opt(publish_time) is not None:
            ok, err = validator.validate_date(publish_time)
            if not ok:
                return False, err

        if _opt(num_storage) is None:
            stock = 0
        else:
            ok, err = validator.validate_quantity(num_storage)
            if not ok:
                return False, err
            stock = validator.to_int(num_storage)

        name = str(book_name).strip()
        bid = str(book_id).strip()
        author = str(auth).strip()
        try:
            if self.get_book_by_id(bid) is not None:
                return False, "A book with this ID already exists."
            db_manager.execute_update(
                "INSERT INTO book (BookName, BookId, Auth, Category, Publisher, PublishTime, "
                "NumStorage, NumCanBorrow, NumBookinged) VALUES (?, ?, ?, ?, ?, ?, ?, ?, 0)",
                (name, bid, author, _opt(category), _opt(publisher), _opt(publish_time), stock, stock),
            )
        except DatabaseError as exc:
            return False, str(exc)
        log_operation("add_book", _actor(), f"added book {bid} '{name}' with {stock} copies")
        return True, f"Book '{name}' (ID: {bid}) added successfully with {stock} copies."

    def get_book_by_id(self, book_id):
        rows = db_manager.execute_query("SELECT * FROM book WHERE BookId = ?", (validator._text(book_id),))
        return Book.from_row(rows[0]) if rows else None

    def get_all_books(self):
        rows = db_manager.execute_query("SELECT * FROM book ORDER BY BookId")
        return [Book.from_row(r) for r in rows]

    def search_books(self, title=None, author=None, category=None, book_id=None, publisher=None):
        """Multi-condition search. Title is a partial match; other fields are exact matches.
        Conditions that are None or blank are ignored. Returns a list of Book."""
        clauses, params = [], []
        t = _opt(title)
        if t is not None:
            escaped = t.replace("!", "!!").replace("%", "!%").replace("_", "!_")
            clauses.append("BookName LIKE ? ESCAPE '!'")
            params.append(f"%{escaped}%")
        for column, value in (
            ("Auth", author),
            ("Category", category),
            ("BookId", book_id),
            ("Publisher", publisher),
        ):
            v = _opt(value)
            if v is not None:
                clauses.append(f"{column} = ?")
                params.append(v)
        sql = "SELECT * FROM book"
        if clauses:
            sql += " WHERE " + " AND ".join(clauses)
        sql += " ORDER BY BookName"
        try:
            return [Book.from_row(r) for r in db_manager.execute_query(sql, params)]
        except DatabaseError as exc:
            log_error("search_books", str(exc))
            return []

    def update_book(self, book_id, book_name=None, auth=None, category=None, publisher=None,
                    publish_time=None, num_storage=None):
        bid = validator._text(book_id)
        changes = {}
        if book_name is not None:
            ok, err = validator.validate_book_title(book_name)
            if not ok:
                return False, err
            changes["BookName"] = str(book_name).strip()
        if auth is not None:
            ok, err = validator.validate_author(auth)
            if not ok:
                return False, err
            changes["Auth"] = str(auth).strip()
        if category is not None:
            ok, err = validator.validate_category(category)
            if not ok:
                return False, err
            changes["Category"] = _opt(category)
        if publisher is not None:
            ok, err = validator.validate_publisher(publisher)
            if not ok:
                return False, err
            changes["Publisher"] = _opt(publisher)
        if publish_time is not None:
            if _opt(publish_time) is None:
                changes["PublishTime"] = None
            else:
                ok, err = validator.validate_date(publish_time)
                if not ok:
                    return False, err
                changes["PublishTime"] = str(publish_time).strip()
        new_total = None
        if num_storage is not None:
            ok, err = validator.validate_quantity(num_storage)
            if not ok:
                return False, err
            new_total = validator.to_int(num_storage)
        if not changes and new_total is None:
            return False, "No changes were provided."

        try:
            with db_manager.transaction() as conn:
                row = conn.execute("SELECT * FROM book WHERE BookId = ?", (bid,)).fetchone()
                if row is None:
                    raise BusinessError("Book not found.")
                if new_total is not None:
                    old_total = row["NumStorage"] or 0
                    old_avail = row["NumCanBorrow"] or 0
                    new_avail = max(0, min(new_total, old_avail + (new_total - old_total)))
                    changes["NumStorage"] = new_total
                    changes["NumCanBorrow"] = new_avail
                set_clause = ", ".join(f"{col} = ?" for col in changes)
                conn.execute(
                    f"UPDATE book SET {set_clause}, UpdateTime = CURRENT_TIMESTAMP WHERE BookId = ?",
                    list(changes.values()) + [bid],
                )
        except (BusinessError, DatabaseError) as exc:
            return False, str(exc)
        log_operation("update_book", _actor(), f"book {bid} updated: {', '.join(changes.keys())}")
        return True, f"Book {bid} updated successfully."

    def delete_book(self, book_id):
        bid = validator._text(book_id)
        try:
            with db_manager.transaction() as conn:
                row = conn.execute("SELECT BookName FROM book WHERE BookId = ?", (bid,)).fetchone()
                if row is None:
                    raise BusinessError("Book not found.")
                records = conn.execute(
                    "SELECT COUNT(*) AS c FROM user_book WHERE BookId = ?", (bid,)
                ).fetchone()["c"]
                if records > 0:
                    raise BusinessError("This book has circulation records and cannot be deleted.")
                conn.execute("DELETE FROM book WHERE BookId = ?", (bid,))
        except (BusinessError, DatabaseError) as exc:
            return False, str(exc)
        log_operation("delete_book", _actor(), f"book {bid} deleted")
        return True, f"Book {bid} deleted successfully."


book_service = BookService()
