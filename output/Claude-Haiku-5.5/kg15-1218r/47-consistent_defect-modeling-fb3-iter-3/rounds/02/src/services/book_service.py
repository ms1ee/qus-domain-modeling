"""Book catalogue management: CRUD, search, status and inventory maintenance."""

from datetime import date, timedelta

from config.settings import LOAN_PERIOD_DAYS
from models.entities import book_from_row
from services.common import ServiceRejected, clean, current_operator, like_pattern
from utils.database import DatabaseError, db_manager
from utils.logger import log_operation
from utils.validators import validator

DB_FAILURE = "The operation failed because of a database error. Please try again."


class BookService:
    # ----- validation / insertion -----------------------------------------------

    def prepare_book_fields(self, book_name, book_id, auth, category=None, publisher=None,
                            publish_time=None, num_storage=0):
        """Validate and normalise book fields. Returns (fields_dict, error)."""
        title = clean(book_name)
        bid = clean(book_id)
        author = clean(auth)
        cat = clean(category) or None
        pub = clean(publisher) or None
        ptime = clean(publish_time) or None
        stock_text = clean(num_storage) or "0"

        checks = [
            validator.validate_book_title(title),
            validator.validate_book_id(bid),
            validator.validate_author(author),
        ]
        if cat is not None:
            checks.append(validator.validate_category(cat))
        if pub is not None:
            checks.append(validator.validate_publisher(pub))
        if ptime is not None:
            checks.append(validator.validate_date(ptime))
        checks.append(validator.validate_non_negative_int(stock_text, "Stock quantity"))
        for ok, err in checks:
            if not ok:
                return None, err
        return {
            "book_name": title,
            "book_id": bid,
            "auth": author,
            "category": cat,
            "publisher": pub,
            "publish_time": ptime,
            "num_storage": int(stock_text),
        }, ""

    def insert_book_record(self, fields):
        """Insert a book whose fields were produced by prepare_book_fields."""
        if self.get_book_by_id(fields["book_id"]) is not None:
            return False, f"Book ID {fields['book_id']} already exists."
        stock = fields["num_storage"]
        try:
            db_manager.execute_update(
                "INSERT INTO book (BookName, BookId, Auth, Category, Publisher, PublishTime, "
                "NumStorage, NumCanBorrow, NumBookinged, CreateTime, UpdateTime) "
                "VALUES (?, ?, ?, ?, ?, ?, ?, ?, 0, CURRENT_TIMESTAMP, CURRENT_TIMESTAMP)",
                (fields["book_name"], fields["book_id"], fields["auth"], fields["category"],
                 fields["publisher"], fields["publish_time"], stock, stock),
            )
        except DatabaseError:
            return False, DB_FAILURE
        log_operation("add_book", current_operator(),
                      f"Added book {fields['book_id']} '{fields['book_name']}' with stock {stock}")
        return True, f"Book '{fields['book_name']}' (ID: {fields['book_id']}) added with {stock} copies."

    def add_book(self, book_name, book_id, auth, category=None, publisher=None, publish_time=None,
                 num_storage=0):
        fields, err = self.prepare_book_fields(book_name, book_id, auth, category, publisher,
                                               publish_time, num_storage)
        if fields is None:
            return False, err
        return self.insert_book_record(fields)

    # ----- lookup ---------------------------------------------------------------

    def get_book_by_id(self, book_id):
        try:
            rows = db_manager.execute_query("SELECT * FROM book WHERE BookId = ?", (clean(book_id),))
        except DatabaseError:
            return None
        return book_from_row(rows[0]) if rows else None

    def _query_books(self, sql, params=()):
        try:
            rows = db_manager.execute_query(sql, params)
        except DatabaseError:
            return []
        return [book_from_row(row) for row in rows]

    def get_all_books(self):
        return self._query_books("SELECT * FROM book ORDER BY BookName, BookId")

    def search_by_title(self, keyword):
        """Fuzzy search: every book whose title contains the keyword."""
        return self._query_books(
            "SELECT * FROM book WHERE BookName LIKE ? ESCAPE '!' ORDER BY BookName",
            (like_pattern(clean(keyword)),),
        )

    def search_by_author(self, author):
        """Exact author match."""
        return self._query_books("SELECT * FROM book WHERE Auth = ? ORDER BY BookName", (clean(author),))

    def search_by_category(self, category):
        return self._query_books("SELECT * FROM book WHERE Category = ? ORDER BY BookName", (clean(category),))

    def search_by_publisher(self, publisher):
        return self._query_books("SELECT * FROM book WHERE Publisher = ? ORDER BY BookName", (clean(publisher),))

    def count_books(self):
        try:
            return int(db_manager.execute_query("SELECT COUNT(*) AS c FROM book")[0]["c"])
        except DatabaseError:
            return 0

    # ----- update / delete ------------------------------------------------------

    def update_book(self, book_id, book_name=None, auth=None, category=None, publisher=None,
                    publish_time=None, num_storage=None):
        """Update selected fields; None means 'keep'. Changing stock keeps the loan count."""
        bid = clean(book_id)
        if self.get_book_by_id(bid) is None:
            return False, "Book not found."
        changes = []
        if book_name is not None:
            value = clean(book_name)
            ok, err = validator.validate_book_title(value)
            if not ok:
                return False, err
            changes.append(("BookName", value))
        if auth is not None:
            value = clean(auth)
            ok, err = validator.validate_author(value)
            if not ok:
                return False, err
            changes.append(("Auth", value))
        if category is not None:
            value = clean(category)
            if value:
                ok, err = validator.validate_category(value)
                if not ok:
                    return False, err
            changes.append(("Category", value or None))
        if publisher is not None:
            value = clean(publisher)
            if value:
                ok, err = validator.validate_publisher(value)
                if not ok:
                    return False, err
            changes.append(("Publisher", value or None))
        if publish_time is not None:
            value = clean(publish_time)
            if value:
                ok, err = validator.validate_date(value)
                if not ok:
                    return False, err
            changes.append(("PublishTime", value or None))
        new_total = None
        if num_storage is not None:
            text = clean(num_storage)
            ok, err = validator.validate_non_negative_int(text, "Stock quantity")
            if not ok:
                return False, err
            new_total = int(text)
        if not changes and new_total is None:
            return False, "No changes were provided."
        try:
            with db_manager.transaction():
                current = self.get_book_by_id(bid)
                if current is None:
                    raise ServiceRejected("Book not found.")
                if new_total is not None:
                    on_loan = current.num_storage - current.num_can_borrow
                    new_available = new_total - on_loan
                    if new_available < 0:
                        raise ServiceRejected(
                            f"Stock cannot be less than the {on_loan} copies currently on loan.")
                    if new_total < current.num_booked:
                        raise ServiceRejected("Stock cannot be less than the current number of reservations.")
                    changes.append(("NumStorage", new_total))
                    changes.append(("NumCanBorrow", new_available))
                assignments = ", ".join(f"{column} = ?" for column, _ in changes)
                values = [value for _, value in changes]
                db_manager.execute_update(
                    f"UPDATE book SET {assignments}, UpdateTime = CURRENT_TIMESTAMP WHERE BookId = ?",
                    (*values, bid),
                )
        except ServiceRejected as exc:
            return False, str(exc)
        except DatabaseError:
            return False, DB_FAILURE
        log_operation("update_book", current_operator(), f"Updated book {bid}")
        return True, "Book information updated successfully."

    def delete_book(self, book_id):
        """Delete a book. Only books without any circulation records can be deleted."""
        bid = clean(book_id)
        try:
            with db_manager.transaction():
                if self.get_book_by_id(bid) is None:
                    raise ServiceRejected("Book not found.")
                rows = db_manager.execute_query(
                    "SELECT COUNT(*) AS c FROM user_book WHERE BookId = ?", (bid,))
                if int(rows[0]["c"]) > 0:
                    raise ServiceRejected("This book has circulation records and cannot be deleted.")
                db_manager.execute_update("DELETE FROM book WHERE BookId = ?", (bid,))
        except ServiceRejected as exc:
            return False, str(exc)
        except DatabaseError:
            return False, DB_FAILURE
        log_operation("delete_book", current_operator(), f"Deleted book {bid}")
        return True, f"Book {bid} deleted."

    # ----- status ---------------------------------------------------------------

    def get_book_status(self, book_id):
        """Return book details with its circulation status, or None if not found."""
        book = self.get_book_by_id(book_id)
        if book is None:
            return None
        try:
            rows = db_manager.execute_query(
                "SELECT r.*, u.Name AS student_name FROM user_book r "
                "JOIN user u ON u.StudentId = r.StudentId "
                "WHERE r.BookId = ? ORDER BY r.BorrowTime, r.RecordId",
                (book.book_id,),
            )
            returned = int(db_manager.execute_query(
                "SELECT COUNT(*) AS c FROM user_book WHERE BookId = ? AND BorrowState = 0 AND BookingState = 0",
                (book.book_id,))[0]["c"])
        except DatabaseError:
            return None
        today = date.today()
        borrowing, reservations = [], []
        for row in rows:
            if int(row["BookingState"] or 0) > 0:
                reservations.append(dict(row))
            elif int(row["BorrowState"] or 0) == 1:
                due = date.fromisoformat(row["BorrowTime"]) + timedelta(days=LOAN_PERIOD_DAYS)
                item = dict(row)
                item["due_date"] = due.isoformat()
                item["overdue"] = today > due
                borrowing.append(item)
        reservations.sort(key=lambda r: int(r["BookingState"]))
        return {
            "book": book,
            "borrowing": borrowing,
            "reservations": reservations,
            "returned_count": returned,
        }


book_service = BookService()
