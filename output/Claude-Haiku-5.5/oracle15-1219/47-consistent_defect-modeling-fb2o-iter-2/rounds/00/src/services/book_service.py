"""Book management: CRUD, inventory maintenance and search."""
from models.entities import Book
from services.auth_service import auth_service
from utils.database import DB_ERROR_MESSAGE, db_manager, db_safe
from utils.logger import log_operation
from utils.validators import validator

UPDATABLE_FIELDS = {
    "book_name": "BookName",
    "auth": "Auth",
    "category": "Category",
    "publisher": "Publisher",
    "publish_time": "PublishTime",
    "num_storage": "NumStorage",
}
OPTIONAL_FIELDS = {"category", "publisher", "publish_time"}
SEARCH_FIELDS = {
    "title": "BookName",
    "author": "Auth",
    "category": "Category",
    "book_id": "BookId",
    "publisher": "Publisher",
}


def _db_failure():
    return (False, DB_ERROR_MESSAGE)


def _clean(value):
    return "" if value is None else str(value).strip()


def _operator():
    user = auth_service.current_user
    return user.student_id if user else "anonymous"


def _validate_field(field, value):
    """Validate one book field. Optional fields accept an empty value."""
    if field == "book_name":
        return validator.validate_book_name(value)
    if field == "book_id":
        return validator.validate_book_id(value)
    if field == "auth":
        return validator.validate_author(value)
    if field == "category":
        return (True, "") if not value else validator.validate_category(value)
    if field == "publisher":
        return (True, "") if not value else validator.validate_publisher(value)
    if field == "publish_time":
        return (True, "") if not value else validator.validate_date(value)
    if field == "num_storage":
        return validator.validate_stock(value)
    return False, f"Unknown field '{field}'."


class BookService:
    """CRUD operations and search for books."""

    @db_safe(_db_failure)
    def add_book(self, book_name, book_id, auth, category=None, publisher=None, publish_time=None, num_storage=0):
        values = {
            "book_name": _clean(book_name),
            "book_id": _clean(book_id),
            "auth": _clean(auth),
            "category": _clean(category) or None,
            "publisher": _clean(publisher) or None,
            "publish_time": _clean(publish_time) or None,
            "num_storage": "0" if num_storage in (None, "") else _clean(num_storage),
        }
        for field, value in values.items():
            ok, err = _validate_field(field, value)
            if not ok:
                return False, err

        stock = int(values["num_storage"])
        bid = values["book_id"]
        if self.get_book_by_id(bid) is not None:
            return False, f"Book ID '{bid}' already exists."

        db_manager.execute_update(
            "INSERT INTO book (BookName, BookId, Auth, Category, Publisher, PublishTime, "
            "NumStorage, NumCanBorrow, NumBookinged) VALUES (?, ?, ?, ?, ?, ?, ?, ?, 0)",
            (values["book_name"], bid, values["auth"], values["category"], values["publisher"],
             values["publish_time"], stock, stock),
        )
        log_operation("BOOK_ADD", _operator(), f"Added book {bid} '{values['book_name']}' stock={stock}")
        return True, f"Book '{values['book_name']}' (ID: {bid}) added successfully with {stock} copies."

    @db_safe(lambda: None)
    def get_book_by_id(self, book_id):
        bid = _clean(book_id)
        if not bid:
            return None
        rows = db_manager.execute_query("SELECT * FROM book WHERE BookId = ?", (bid,))
        return Book.from_row(rows[0]) if rows else None

    @db_safe(lambda: [])
    def get_all_books(self):
        rows = db_manager.execute_query("SELECT * FROM book ORDER BY BookName, BookId")
        return [Book.from_row(r) for r in rows]

    @db_safe(_db_failure)
    def update_book(self, book_id, **fields):
        bid = _clean(book_id)
        if not fields:
            return False, "No changes were specified."

        updates = {}
        for key, raw in fields.items():
            if key not in UPDATABLE_FIELDS:
                return False, f"Unknown field '{key}'."
            value = _clean(raw)
            if key in OPTIONAL_FIELDS:
                value = value or None
            ok, err = _validate_field(key, value)
            if not ok:
                return False, err
            updates[key] = value

        with db_manager.transaction() as cur:
            cur.execute("SELECT * FROM book WHERE BookId = ?", (bid,))
            row = cur.fetchone()
            if row is None:
                return False, "Book not found."

            sets, params = [], []
            for key, value in updates.items():
                if key == "num_storage":
                    new_total = int(value)
                    on_loan = row["NumStorage"] - row["NumCanBorrow"]
                    new_available = new_total - on_loan
                    if new_available < 0:
                        return False, f"Stock cannot be less than the {on_loan} copies currently on loan."
                    if row["NumBookinged"] > new_total:
                        return False, f"Stock cannot be less than the {row['NumBookinged']} pending reservations."
                    sets.extend(["NumStorage = ?", "NumCanBorrow = ?"])
                    params.extend([new_total, new_available])
                else:
                    sets.append(f"{UPDATABLE_FIELDS[key]} = ?")
                    params.append(value)

            sets.append("UpdateTime = CURRENT_TIMESTAMP")
            params.append(bid)
            cur.execute(f"UPDATE book SET {', '.join(sets)} WHERE BookId = ?", tuple(params))

        log_operation("BOOK_UPDATE", _operator(), f"Updated book {bid}: {', '.join(sorted(updates))}")
        return True, f"Book '{bid}' updated successfully. Changes confirmed in the database."

    @db_safe(_db_failure)
    def delete_book(self, book_id):
        bid = _clean(book_id)
        if not bid:
            return False, "Book ID cannot be empty."
        with db_manager.transaction() as cur:
            cur.execute("SELECT BookName FROM book WHERE BookId = ?", (bid,))
            row = cur.fetchone()
            if row is None:
                return False, "Book not found."
            cur.execute("SELECT COUNT(*) AS cnt FROM user_book WHERE BookId = ?", (bid,))
            if cur.fetchone()["cnt"] > 0:
                return False, "This book has circulation records and cannot be deleted."
            cur.execute("DELETE FROM book WHERE BookId = ?", (bid,))
        log_operation("BOOK_DELETE", _operator(), f"Deleted book {bid}")
        return True, f"Book '{row['BookName']}' (ID: {bid}) deleted."

    @db_safe(lambda: [])
    def search_books(self, field, keyword):
        column = SEARCH_FIELDS.get(field)
        kw = _clean(keyword)
        if column is None or not kw:
            return []
        if field == "title":
            escaped = kw.replace("\\", "\\\\").replace("%", "\\%").replace("_", "\\_")
            rows = db_manager.execute_query(
                "SELECT * FROM book WHERE BookName LIKE ? ESCAPE '\\' ORDER BY BookName",
                (f"%{escaped}%",),
            )
        else:
            rows = db_manager.execute_query(
                f"SELECT * FROM book WHERE {column} = ? ORDER BY BookName",
                (kw,),
            )
        return [Book.from_row(r) for r in rows]


book_service = BookService()
