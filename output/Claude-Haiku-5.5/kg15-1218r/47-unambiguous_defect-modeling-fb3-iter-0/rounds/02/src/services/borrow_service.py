"""Circulation service: borrowing, returning, reservation queue and loan queries."""

from config.settings import ADMIN_BORROW_LIMIT, LOAN_PERIOD_DAYS, USER_BORROW_LIMIT
from models.book import Book
from models.user import User
from services.auth_service import auth_service
from utils.database import DatabaseError, db_manager
from utils.dates import add_days, days_between, is_overdue, today_str
from utils.logger import log_operation
from utils.validators import validator


class _Rejected(Exception):
    """A business-rule violation inside a transaction. Causes a rollback."""


def _clean(value):
    return "" if value is None else str(value).strip()


def _actor():
    return auth_service.current_student_id() or "system"


def count_user_loans(conn, student_id):
    rows = db_manager.tx_query(
        conn,
        "SELECT COUNT(*) AS c FROM user_book WHERE StudentId = ? AND BorrowState = 1",
        (student_id,),
    )
    return int(rows[0]["c"]) if rows else 0


def count_book_loans(conn, book_id):
    rows = db_manager.tx_query(
        conn,
        "SELECT COUNT(*) AS c FROM user_book WHERE BookId = ? AND BorrowState = 1",
        (book_id,),
    )
    return int(rows[0]["c"]) if rows else 0


def remove_queue_entry(conn, book_id, student_id, position):
    """Remove a reservation at the given queue position and renumber the rest of the queue."""
    db_manager.tx_update(
        conn,
        "UPDATE user_book SET BookingState = 0, UpdateTime = CURRENT_TIMESTAMP "
        "WHERE StudentId = ? AND BookId = ?",
        (student_id, book_id),
    )
    db_manager.tx_update(
        conn,
        "UPDATE user_book SET BookingState = BookingState - 1, UpdateTime = CURRENT_TIMESTAMP "
        "WHERE BookId = ? AND BookingState > ?",
        (book_id, position),
    )
    db_manager.tx_update(
        conn,
        "UPDATE book SET NumBookinged = CASE WHEN NumBookinged > 0 THEN NumBookinged - 1 ELSE 0 END "
        "WHERE BookId = ?",
        (book_id,),
    )


def _fetch_user(conn, sid):
    rows = db_manager.tx_query(conn, "SELECT * FROM user WHERE StudentId = ?", (sid,))
    if not rows:
        raise _Rejected("Student ID not found. Please register before using the library.")
    return User.from_row(rows[0])


def _fetch_book(conn, bid):
    rows = db_manager.tx_query(conn, "SELECT * FROM book WHERE BookId = ?", (bid,))
    if not rows:
        raise _Rejected(f"Book {bid} does not exist.")
    return Book.from_row(rows[0])


def _fetch_link(conn, sid, bid):
    rows = db_manager.tx_query(
        conn, "SELECT * FROM user_book WHERE StudentId = ? AND BookId = ?", (sid, bid)
    )
    return rows[0] if rows else None


def _queue_position(link):
    return int(link.get("BookingState") or 0) if link else 0


def _log_circulation(conn, sid, bid, action):
    db_manager.tx_update(
        conn,
        "INSERT INTO circulation_log (StudentId, BookId, Action) VALUES (?, ?, ?)",
        (sid, bid, action),
    )


class BorrowService:
    # ----- public operations ----------------------------------------------
    def borrow_book(self, student_id, book_id):
        """Borrow a book. The borrower must be identified by a logged-in session."""
        current = auth_service.current_user
        if current is None:
            log_operation("BORROW_REJECTED", _clean(student_id) or "-", "no logged-in session")
            return False, "Authentication required: please log in before borrowing a book."
        if not current.is_administrator and _clean(student_id) != current.student_id:
            log_operation("BORROW_REJECTED", current.student_id, "borrow attempted for another student ID")
            return False, "You can only borrow books under your own student ID."
        return self._run(student_id, book_id, "BORROW", self._do_borrow)

    def return_book(self, student_id, book_id):
        return self._run(student_id, book_id, "RETURN", self._do_return)

    def reserve_book(self, student_id, book_id):
        return self._run(student_id, book_id, "RESERVE", self._do_reserve)

    def cancel_reservation(self, student_id, book_id):
        return self._run(student_id, book_id, "CANCEL_RESERVATION", self._do_cancel)

    def _run(self, student_id, book_id, operation, handler):
        sid = _clean(student_id)
        bid = _clean(book_id)
        ok, error = validator.validate_student_id(sid)
        if not ok:
            return False, error
        ok, error = validator.validate_book_id(bid)
        if not ok:
            return False, error
        try:
            with db_manager.transaction() as conn:
                message = handler(conn, sid, bid)
        except (_Rejected, DatabaseError) as exc:
            log_operation(f"{operation}_REJECTED", sid, f"book={bid}: {exc}")
            return False, str(exc)
        log_operation(operation, sid, f"book={bid}: {message}")
        return True, message

    # ----- transactional handlers -----------------------------------------
    def _do_borrow(self, conn, sid, bid):
        user = _fetch_user(conn, sid)
        book = _fetch_book(conn, bid)
        link = _fetch_link(conn, sid, bid)
        title = book.book_name

        if link and int(link.get("BorrowState") or 0) == 1:
            raise _Rejected(f"You have already borrowed '{title}'. Duplicate borrowing is not allowed.")

        limit = ADMIN_BORROW_LIMIT if user.is_administrator else USER_BORROW_LIMIT
        if count_user_loans(conn, sid) >= limit:
            raise _Rejected(f"Borrowing limit reached: at most {limit} books per account. Return a book first.")

        position = _queue_position(link)
        if position > 0:
            if book.num_can_borrow < position:
                raise _Rejected(
                    f"You are number {position} in the reservation queue for '{title}'. "
                    "The book is not yet available for you."
                )
        else:
            if book.num_can_borrow <= 0:
                raise _Rejected(
                    f"Insufficient stock: '{title}' has no copies available right now. "
                    "You can reserve it instead."
                )
            if book.num_can_borrow - book.num_booking <= 0:
                raise _Rejected(
                    "All available copies are held for users in the reservation queue. "
                    "Please reserve the book instead."
                )

        today = today_str()
        if position > 0:
            remove_queue_entry(conn, bid, sid, position)
        if link:
            db_manager.tx_update(
                conn,
                "UPDATE user_book SET BorrowState = 1, BorrowTime = ?, ReturnTime = NULL, "
                "BookingState = 0, UpdateTime = CURRENT_TIMESTAMP WHERE StudentId = ? AND BookId = ?",
                (today, sid, bid),
            )
        else:
            db_manager.tx_update(
                conn,
                "INSERT INTO user_book (StudentId, BookId, BorrowTime, ReturnTime, BorrowState, BookingState) "
                "VALUES (?, ?, ?, NULL, 1, 0)",
                (sid, bid, today),
            )
        changed = db_manager.tx_update(
            conn,
            "UPDATE book SET NumStorage = NumStorage - 1, NumCanBorrow = NumCanBorrow - 1, "
            "UpdateTime = CURRENT_TIMESTAMP WHERE BookId = ? AND NumStorage > 0 AND NumCanBorrow > 0",
            (bid,),
        )
        if changed != 1:
            raise _Rejected(f"Insufficient stock: '{title}' is no longer available.")
        _log_circulation(conn, sid, bid, "BORROW")

        due = add_days(today, LOAN_PERIOD_DAYS)
        return (
            f"Borrow successful! '{title}' (ID {bid}) was borrowed on {today}. "
            f"Due date: {due}. Copies left on shelf: {book.num_can_borrow - 1}."
        )

    def _do_return(self, conn, sid, bid):
        book = _fetch_book(conn, bid)
        link = _fetch_link(conn, sid, bid)
        if not link or int(link.get("BorrowState") or 0) != 1:
            raise _Rejected("No active loan of this book was found for this student ID.")

        today = today_str()
        borrow_time = str(link.get("BorrowTime"))
        db_manager.tx_update(
            conn,
            "UPDATE user_book SET BorrowState = 0, ReturnTime = ?, UpdateTime = CURRENT_TIMESTAMP "
            "WHERE StudentId = ? AND BookId = ?",
            (today, sid, bid),
        )
        db_manager.tx_update(
            conn,
            "UPDATE book SET NumStorage = NumStorage + 1, NumCanBorrow = NumCanBorrow + 1, "
            "UpdateTime = CURRENT_TIMESTAMP WHERE BookId = ?",
            (bid,),
        )
        _log_circulation(conn, sid, bid, "RETURN")

        message = (
            f"Return successful! '{book.book_name}' was returned on {today}. "
            f"Copies on shelf: {book.num_storage + 1}."
        )
        late_days = days_between(borrow_time, today) - LOAN_PERIOD_DAYS
        if late_days > 0:
            message += f" Note: the book was returned {late_days} day(s) after the due date."
        if book.num_booking > 0:
            nxt = db_manager.tx_query(
                conn,
                "SELECT StudentId FROM user_book WHERE BookId = ? AND BookingState > 0 "
                "ORDER BY BookingState LIMIT 1",
                (bid,),
            )
            if nxt:
                next_sid = nxt[0]["StudentId"]
                name_rows = db_manager.tx_query(conn, "SELECT Name FROM user WHERE StudentId = ?", (next_sid,))
                next_name = name_rows[0]["Name"] if name_rows else next_sid
                message += (
                    f" Next in the reservation queue: {next_name} (student ID {next_sid}). "
                    "Please notify this user; the copy is held for them."
                )
        return message

    def _do_reserve(self, conn, sid, bid):
        _fetch_user(conn, sid)
        book = _fetch_book(conn, bid)
        link = _fetch_link(conn, sid, bid)
        title = book.book_name

        if link and int(link.get("BorrowState") or 0) == 1:
            raise _Rejected("You currently have this book on loan. It cannot be reserved.")
        if _queue_position(link) > 0:
            raise _Rejected(
                f"You are already in the reservation queue for '{title}' at position {_queue_position(link)}."
            )
        if book.num_can_borrow > 0:
            raise _Rejected(
                f"'{title}' has {book.num_can_borrow} copy/copies available. "
                "Please borrow it directly instead of reserving it."
            )
        total_copies = book.num_storage + count_book_loans(conn, bid)
        if book.num_booking >= total_copies:
            raise _Rejected(f"The reservation queue for '{title}' is full.")

        position = book.num_booking + 1
        today = today_str()
        if link:
            db_manager.tx_update(
                conn,
                "UPDATE user_book SET BorrowState = 0, BookingState = ?, BorrowTime = ?, "
                "UpdateTime = CURRENT_TIMESTAMP WHERE StudentId = ? AND BookId = ?",
                (position, today, sid, bid),
            )
        else:
            db_manager.tx_update(
                conn,
                "INSERT INTO user_book (StudentId, BookId, BorrowTime, ReturnTime, BorrowState, BookingState) "
                "VALUES (?, ?, ?, NULL, 0, ?)",
                (sid, bid, today, position),
            )
        db_manager.tx_update(
            conn,
            "UPDATE book SET NumBookinged = NumBookinged + 1, UpdateTime = CURRENT_TIMESTAMP WHERE BookId = ?",
            (bid,),
        )
        return (
            f"Reservation successful! You are number {position} in the queue for '{title}' (ID {bid}). "
            "You will be notified when a copy is returned."
        )

    def _do_cancel(self, conn, sid, bid):
        link = _fetch_link(conn, sid, bid)
        position = _queue_position(link)
        if position == 0:
            raise _Rejected("You do not have a reservation for this book.")
        book = _fetch_book(conn, bid)
        remove_queue_entry(conn, bid, sid, position)
        return f"Reservation for '{book.book_name}' has been cancelled and the queue was updated."

    # ----- queries ---------------------------------------------------------
    def get_current_loans(self, student_id):
        rows = db_manager.execute_query(
            "SELECT ub.BookId AS book_id, b.BookName AS title, ub.BorrowTime AS borrow_time "
            "FROM user_book ub JOIN book b ON b.BookId = ub.BookId "
            "WHERE ub.StudentId = ? AND ub.BorrowState = 1 ORDER BY ub.BorrowTime",
            (_clean(student_id),),
        )
        return self._add_due_info(rows)

    def get_all_active_loans(self):
        rows = db_manager.execute_query(
            "SELECT ub.StudentId AS student_id, u.Name AS name, ub.BookId AS book_id, "
            "b.BookName AS title, ub.BorrowTime AS borrow_time "
            "FROM user_book ub JOIN user u ON u.StudentId = ub.StudentId "
            "JOIN book b ON b.BookId = ub.BookId WHERE ub.BorrowState = 1 ORDER BY ub.BorrowTime"
        )
        return self._add_due_info(rows)

    def get_overdue_loans(self):
        return [row for row in self.get_all_active_loans() if row["overdue"]]

    def get_reservations(self, student_id):
        return db_manager.execute_query(
            "SELECT ub.BookId AS book_id, b.BookName AS title, ub.BookingState AS position "
            "FROM user_book ub JOIN book b ON b.BookId = ub.BookId "
            "WHERE ub.StudentId = ? AND ub.BookingState > 0 ORDER BY b.BookName",
            (_clean(student_id),),
        )

    def get_all_reservations(self):
        return db_manager.execute_query(
            "SELECT ub.BookId AS book_id, b.BookName AS title, ub.BookingState AS position, "
            "ub.StudentId AS student_id, u.Name AS name "
            "FROM user_book ub JOIN book b ON b.BookId = ub.BookId "
            "JOIN user u ON u.StudentId = ub.StudentId "
            "WHERE ub.BookingState > 0 ORDER BY ub.BookId, ub.BookingState"
        )

    def get_past_records(self, student_id):
        return db_manager.execute_query(
            "SELECT ub.BookId AS book_id, b.BookName AS title, ub.BorrowTime AS borrow_time, "
            "ub.ReturnTime AS return_time FROM user_book ub JOIN book b ON b.BookId = ub.BookId "
            "WHERE ub.StudentId = ? AND ub.BorrowState = 0 AND ub.BookingState = 0 "
            "AND ub.ReturnTime IS NOT NULL ORDER BY ub.ReturnTime DESC",
            (_clean(student_id),),
        )

    @staticmethod
    def _add_due_info(rows):
        for row in rows:
            row["due_date"] = add_days(row["borrow_time"], LOAN_PERIOD_DAYS)
            row["overdue"] = is_overdue(row["borrow_time"])
        return rows


borrow_service = BorrowService()
