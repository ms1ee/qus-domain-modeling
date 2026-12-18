"""Book catalogue service: CRUD, multi-condition search and book status."""
from models.book import Book
from services.common import clean, current_actor, guarded
from utils.database import db_manager, fetch_one
from utils.logger import log_operation
from utils.validators import validator

_UPDATABLE_COLUMNS = {
    "book_name": "BookName",
    "author": "Auth",
    "category": "Category",
    "publisher": "Publisher",
    "publish_time": "PublishTime",
    "num_storage": "NumStorage",
}
_NULLABLE_FIELDS = ("category", "publisher", "publish_time")


class BookService:
    def _query(self, where, params=()):
        rows = db_manager.execute_query(f"SELECT * FROM book WHERE {where} ORDER BY BookName, BookId",
                                        params)
        return [Book.from_row(row) for row in rows]

    @guarded("optional")
    def get_book_by_id(self, book_id):
        rows = db_manager.execute_query("SELECT * FROM book WHERE BookId = ?", (clean(book_id),))
        return Book.from_row(rows[0]) if rows else None

    @guarded("list")
    def get_all_books(self):
        return self._query("1 = 1")

    @guarded("result")
    def add_book(self, book_name, book_id, auth, category=None, publisher=None,
                 publish_time=None, num_storage=0):
        name = clean(book_name)
        bid = clean(book_id)
        author = clean(auth)
        cat = clean(category)
        pub = clean(publisher)
        ptime = clean(publish_time)
        stock = clean(num_storage) or "0"
        checks = [
            validator.validate_book_name(name),
            validator.validate_book_id(bid),
            validator.validate_author(author),
            validator.validate_category(cat),
            validator.validate_publisher(pub),
            validator.validate_date(ptime) if ptime else (True, ""),
            validator.validate_non_negative_int(stock),
        ]
        for ok, msg in checks:
            if not ok:
                return False, msg
        if self.get_book_by_id(bid) is not None:
            return False, f"Book ID {bid} already exists."
        quantity = int(stock)
        db_manager.execute_update(
            "INSERT INTO book (BookName, BookId, Auth, Category, Publisher, PublishTime, "
            "NumStorage, NumCanBorrow, NumBookinged) VALUES (?, ?, ?, ?, ?, ?, ?, ?, 0)",
            (name, bid, author, cat or None, pub or None, ptime or None, quantity, quantity),
        )
        log_operation("book add", current_actor(), f"added book {bid} '{name}' with {quantity} copies")
        return True, f"Book '{name}' (ID: {bid}) added successfully with {quantity} copies."

    @guarded("result")
    def update_book(self, book_id, **changes):
        bid = clean(book_id)
        if self.get_book_by_id(bid) is None:
            return False, "Book not found."
        if not changes:
            return False, "No changes were provided."
        values = {}
        for key, raw in changes.items():
            if key not in _UPDATABLE_COLUMNS:
                return False, f"Field '{key}' cannot be updated."
            if raw is None:
                continue
            text = clean(raw)
            if key == "book_name":
                ok, msg = validator.validate_book_name(text)
            elif key == "author":
                ok, msg = validator.validate_author(text)
            elif key == "category":
                ok, msg = validator.validate_category(text)
            elif key == "publisher":
                ok, msg = validator.validate_publisher(text)
            elif key == "publish_time":
                ok, msg = validator.validate_date(text) if text else (True, "")
            else:
                ok, msg = validator.validate_non_negative_int(text)
            if not ok:
                return False, msg
            if key == "num_storage":
                values[key] = int(text)
            elif key in _NULLABLE_FIELDS and text == "":
                values[key] = None
            else:
                values[key] = text
        if not values:
            return False, "No changes were provided."

        def work(conn):
            current = fetch_one(conn, "SELECT NumStorage, NumCanBorrow, NumBookinged FROM book WHERE BookId = ?",
                                (bid,))
            if current is None:
                return False, "Book not found."
            on_loan = fetch_one(conn, "SELECT COUNT(*) AS c FROM user_book WHERE BookId = ? AND BorrowState = 1",
                                (bid,))["c"]
            assignments, params = [], []
            for key, value in values.items():
                if key == "num_storage":
                    if value < on_loan:
                        return False, f"Total stock cannot be lower than the {on_loan} copies currently on loan."
                    if value < current["NumBookinged"]:
                        return False, (f"Total stock cannot be lower than the {current['NumBookinged']} "
                                       "active reservations.")
                    shelf = value - on_loan
                    assignments += ["NumStorage = ?", "NumCanBorrow = ?"]
                    params += [shelf, shelf]
                else:
                    assignments.append(f"{_UPDATABLE_COLUMNS[key]} = ?")
                    params.append(value)
            assignments.append("UpdateTime = CURRENT_TIMESTAMP")
            params.append(bid)
            conn.execute(f"UPDATE book SET {', '.join(assignments)} WHERE BookId = ?", tuple(params))
            return True, "Book information updated successfully."

        ok, msg = db_manager.run_in_transaction(work)
        if ok:
            log_operation("book update", current_actor(), f"updated book {bid}: {', '.join(values)}")
        return ok, msg

    @guarded("result")
    def delete_book(self, book_id):
        bid = clean(book_id)

        def work(conn):
            book = fetch_one(conn, "SELECT BookName FROM book WHERE BookId = ?", (bid,))
            if book is None:
                return False, "Book not found."
            records = fetch_one(conn, "SELECT COUNT(*) AS c FROM user_book WHERE BookId = ?", (bid,))["c"]
            if records:
                return False, "This book has circulation records and cannot be deleted."
            conn.execute("DELETE FROM book WHERE BookId = ?", (bid,))
            return True, f"Book '{book['BookName']}' (ID: {bid}) has been deleted."

        ok, msg = db_manager.run_in_transaction(work)
        if ok:
            log_operation("book delete", current_actor(), f"deleted book {bid}")
        return ok, msg

    @guarded("list")
    def search_by_title(self, keyword):
        kw = clean(keyword)
        if not kw:
            return []
        escaped = kw.replace("\\", "\\\\").replace("%", "\\%").replace("_", "\\_")
        return self._query("BookName LIKE ? ESCAPE '\\'", (f"%{escaped}%",))

    @guarded("list")
    def search_by_author(self, author):
        return self._query("Auth = ?", (clean(author),))

    @guarded("list")
    def search_by_category(self, category):
        return self._query("Category = ?", (clean(category),))

    @guarded("list")
    def search_by_book_id(self, book_id):
        return self._query("BookId = ?", (clean(book_id),))

    @guarded("list")
    def search_by_publisher(self, publisher):
        return self._query("Publisher = ?", (clean(publisher),))

    @guarded("optional")
    def get_book_status(self, book_id):
        bid = clean(book_id)
        book = self.get_book_by_id(bid)
        if book is None:
            return None
        loans = db_manager.execute_query(
            "SELECT ub.StudentId, u.Name, ub.BorrowTime FROM user_book ub "
            "LEFT JOIN user u ON u.StudentId = ub.StudentId "
            "WHERE ub.BookId = ? AND ub.BorrowState = 1 ORDER BY ub.BorrowTime, ub.Id",
            (bid,),
        )
        reservations = db_manager.execute_query(
            "SELECT ub.StudentId, u.Name, ub.BookingState FROM user_book ub "
            "LEFT JOIN user u ON u.StudentId = ub.StudentId "
            "WHERE ub.BookId = ? AND ub.BookingState > 0 ORDER BY ub.BookingState",
            (bid,),
        )
        total = db_manager.execute_query(
            "SELECT COUNT(*) AS c FROM user_book WHERE BookId = ? AND BookingState = 0", (bid,))
        return {
            "book": book,
            "loans": loans,
            "reservations": reservations,
            "total_borrows": int(total[0]["c"]) if total else 0,
        }


book_service = BookService()
