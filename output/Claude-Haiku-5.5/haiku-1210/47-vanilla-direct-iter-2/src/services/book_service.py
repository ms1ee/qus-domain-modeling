"""Book information management: CRUD, search, and inventory consistency."""
import sqlite3

from services.auth_service import auth_service
from utils.database import DatabaseError, db_manager, fetch_dicts
from utils.logger import log_error, log_operation
from utils.validators import validator

BOOK_COLUMNS = (
    "BookName, BookId, Auth, Category, Publisher, PublishTime, "
    "NumStorage, NumCanBorrow, NumBookinged, CreateTime, UpdateTime"
)


def _opt(value):
    if value is None:
        return None
    text = str(value).strip()
    return text or None


def _operator():
    user = auth_service.current_user
    return user["StudentId"] if user else "system"


class BookService:
    def _query(self, sql, params=()):
        try:
            return db_manager.execute_query(sql, params)
        except DatabaseError:
            return []

    def add_book(self, book_name, book_id, auth, category=None, publisher=None, publish_time=None, num_storage=0):
        stock_text = "0" if num_storage is None else str(num_storage).strip()
        checks = (
            validator.validate_book_name(book_name),
            validator.validate_book_id(book_id),
            validator.validate_author(auth),
            validator.validate_category(category),
            validator.validate_publisher(publisher),
            validator.validate_optional_date(publish_time),
            validator.validate_stock(stock_text),
        )
        for valid, error in checks:
            if not valid:
                return False, error
        bid = str(book_id).strip()
        if self.get_book_by_id(bid):
            return False, f"Book ID '{bid}' already exists."
        stock = int(stock_text)
        try:
            db_manager.execute_update(
                "INSERT INTO book (BookName, BookId, Auth, Category, Publisher, PublishTime, "
                "NumStorage, NumCanBorrow, NumBookinged) VALUES (?, ?, ?, ?, ?, ?, ?, ?, 0)",
                (
                    str(book_name).strip(),
                    bid,
                    str(auth).strip(),
                    _opt(category),
                    _opt(publisher),
                    _opt(publish_time),
                    stock,
                    stock,
                ),
            )
        except DatabaseError:
            return False, "Failed to add the book because of a database error."
        log_operation("book_add", _operator(), f"added book {bid} '{str(book_name).strip()}' stock={stock}")
        return True, f"Book '{str(book_name).strip()}' ({bid}) added successfully with {stock} copies."

    def get_book_by_id(self, book_id):
        bid = "" if book_id is None else str(book_id).strip()
        if not bid:
            return None
        rows = self._query(f"SELECT {BOOK_COLUMNS} FROM book WHERE BookId = ?", (bid,))
        return rows[0] if rows else None

    def get_all_books(self):
        return self._query(f"SELECT {BOOK_COLUMNS} FROM book ORDER BY BookName")

    def count_books(self):
        rows = self._query("SELECT COUNT(*) AS cnt FROM book")
        return rows[0]["cnt"] if rows else 0

    def search_by_title(self, keyword):
        text = "" if keyword is None else str(keyword).strip()
        escaped = text.replace("\\", "\\\\").replace("%", "\\%").replace("_", "\\_")
        return self._query(
            f"SELECT {BOOK_COLUMNS} FROM book WHERE BookName LIKE ? ESCAPE '\\' ORDER BY BookName",
            (f"%{escaped}%",),
        )

    def search_by_author(self, author):
        return self._query(
            f"SELECT {BOOK_COLUMNS} FROM book WHERE Auth = ? ORDER BY BookName",
            (str(author or "").strip(),),
        )

    def search_by_category(self, category):
        return self._query(
            f"SELECT {BOOK_COLUMNS} FROM book WHERE Category = ? ORDER BY BookName",
            (str(category or "").strip(),),
        )

    def search_by_publisher(self, publisher):
        return self._query(
            f"SELECT {BOOK_COLUMNS} FROM book WHERE Publisher = ? ORDER BY BookName",
            (str(publisher or "").strip(),),
        )

    def search_by_book_id(self, book_id):
        book = self.get_book_by_id(book_id)
        return [book] if book else []

    def update_book(self, book_id, **fields):
        allowed = {
            "book_name": "BookName",
            "auth": "Auth",
            "category": "Category",
            "publisher": "Publisher",
            "publish_time": "PublishTime",
            "num_storage": "NumStorage",
        }
        checkers = {
            "book_name": validator.validate_book_name,
            "auth": validator.validate_author,
            "category": validator.validate_category,
            "publisher": validator.validate_publisher,
            "publish_time": validator.validate_optional_date,
            "num_storage": validator.validate_stock,
        }
        if not fields:
            return False, "Nothing to update."
        unknown = [key for key in fields if key not in allowed]
        if unknown:
            return False, f"Unknown field(s): {', '.join(unknown)}"
        for key, value in fields.items():
            valid, error = checkers[key]("" if value is None else str(value))
            if not valid:
                return False, error
        bid = str(book_id or "").strip()
        try:
            with db_manager.transaction() as conn:
                rows = fetch_dicts(conn, "SELECT * FROM book WHERE BookId = ?", (bid,))
                if not rows:
                    raise ValueError("Book not found.")
                current = rows[0]
                assignments = []
                params = []
                for key, value in fields.items():
                    column = allowed[key]
                    if key == "num_storage":
                        new_total = int(str(value).strip())
                        loaned = current["NumStorage"] - current["NumCanBorrow"]
                        if new_total < loaned:
                            raise ValueError(
                                f"Stock cannot be lower than the {loaned} copy(ies) currently on loan."
                            )
                        if new_total < current["NumBookinged"]:
                            raise ValueError(
                                f"Stock cannot be lower than the {current['NumBookinged']} reservation(s)."
                            )
                        assignments.append("NumStorage = ?")
                        params.append(new_total)
                        assignments.append("NumCanBorrow = ?")
                        params.append(new_total - loaned)
                    elif key in ("category", "publisher", "publish_time"):
                        assignments.append(f"{column} = ?")
                        params.append(_opt(value))
                    else:
                        assignments.append(f"{column} = ?")
                        params.append(str(value).strip())
                conn.execute(
                    f"UPDATE book SET {', '.join(assignments)}, UpdateTime = CURRENT_TIMESTAMP "
                    "WHERE BookId = ?",
                    tuple(params + [bid]),
                )
        except ValueError as exc:
            return False, str(exc)
        except (DatabaseError, sqlite3.Error) as exc:
            log_error("book_update", str(exc))
            return False, "Update failed because of a database error."
        log_operation("book_update", _operator(), f"book {bid} updated: {', '.join(fields.keys())}")
        return True, "Book information updated successfully. Changes have been saved."

    def delete_book(self, book_id):
        bid = str(book_id or "").strip()
        title = {"name": bid}
        try:
            with db_manager.transaction() as conn:
                rows = fetch_dicts(conn, "SELECT BookName FROM book WHERE BookId = ?", (bid,))
                if not rows:
                    raise ValueError("Book not found.")
                title["name"] = rows[0]["BookName"]
                count = fetch_dicts(
                    conn, "SELECT COUNT(*) AS cnt FROM user_book WHERE BookId = ?", (bid,)
                )[0]["cnt"]
                if count:
                    raise ValueError(
                        "This book has circulation records and cannot be deleted."
                    )
                conn.execute("DELETE FROM book WHERE BookId = ?", (bid,))
        except ValueError as exc:
            return False, str(exc)
        except (DatabaseError, sqlite3.Error) as exc:
            log_error("book_delete", str(exc))
            return False, "Deletion failed because of a database error."
        log_operation("book_delete", _operator(), f"deleted book {bid}")
        return True, f"Book '{title['name']}' ({bid}) has been deleted."


book_service = BookService()
