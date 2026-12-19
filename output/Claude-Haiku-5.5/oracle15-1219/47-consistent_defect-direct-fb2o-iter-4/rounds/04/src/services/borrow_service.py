"""Circulation service: borrowing, returning, reservations and circulation history."""
from datetime import date, datetime, timedelta

from config.settings import (
    DATE_FORMAT,
    LOAN_PERIOD_DAYS,
    MAX_BORROW_ADMIN,
    MAX_BORROW_REGULAR,
    MAX_COPIES_PER_USER_PER_BOOK,
)
from services.auth_service import auth_service
from utils.database import DatabaseError, db_manager, fetch_dicts
from utils.logger import log_error, log_operation
from utils.validators import validator

_SELECT_HISTORY = (
    "SELECT ub.RecordId, ub.StudentId, ub.BookId, ub.BorrowTime, ub.ReturnTime, "
    "ub.BookingState, b.BookName FROM user_book ub JOIN book b ON b.BookId = ub.BookId"
)


def _today():
    return date.today().strftime(DATE_FORMAT)


def _due_date(borrow_time):
    return (datetime.strptime(borrow_time, DATE_FORMAT).date() + timedelta(days=LOAN_PERIOD_DAYS)).strftime(DATE_FORMAT)


def _clean(value):
    return "" if value is None else str(value).strip()


class BorrowService:
    """Implements borrowing, returning, reservation queues and history queries."""

    def _validate_ids(self, student_id, book_id):
        ok, msg = validator.validate_student_id(student_id)
        if not ok:
            return msg
        ok, msg = validator.validate_book_id(book_id)
        if not ok:
            return msg
        return None

    def _authentication_error(self, sid):
        """Authentication gate: borrowing requires a logged-in session for the borrower."""
        current = auth_service.current_user
        if current is None:
            return "Authentication required: please log in (login) before borrowing a book."
        if not auth_service.is_admin() and current.get("StudentId") != sid:
            return "Authentication failed: you can only borrow books under your own student ID."
        return None

    def borrow_book(self, student_id, book_id):
        """Borrow a book. The user must be logged in; the borrower is identified by the student ID."""
        sid, bid = _clean(student_id), _clean(book_id)
        error = self._validate_ids(sid, bid)
        if error:
            log_operation("BORROW_FAILED", sid or "anonymous", f"Book {bid or '?'}: {error}")
            return False, error
        error = self._authentication_error(sid)
        if error:
            log_operation("BORROW_FAILED", sid, f"Book {bid}: {error}")
            return False, error
        try:
            with db_manager.transaction() as conn:
                books = fetch_dicts(conn, "SELECT BookName, NumCanBorrow FROM book WHERE BookId = ?", (bid,))
                if not books:
                    log_operation("BORROW_FAILED", sid, f"Book {bid}: book does not exist")
                    return False, f"Book '{bid}' does not exist."
                title = books[0]["BookName"]
                users = fetch_dicts(conn, "SELECT IsAdmin FROM user WHERE StudentId = ?", (sid,))
                is_admin = bool(users) and int(users[0]["IsAdmin"] or 0) == 1
                # Duplicate borrowing check comes before the stock check.
                same = fetch_dicts(
                    conn,
                    "SELECT COUNT(*) AS cnt FROM user_book WHERE StudentId = ? AND BookId = ? AND BorrowState = 1",
                    (sid, bid),
                )[0]["cnt"]
                if same >= MAX_COPIES_PER_USER_PER_BOOK:
                    log_operation("BORROW_FAILED", sid, f"Book {bid}: duplicate borrowing blocked")
                    return False, (
                        f"You have already borrowed '{title}' ({same} copies); this book has already been "
                        f"borrowed by the current user. The maximum is {MAX_COPIES_PER_USER_PER_BOOK} copies per book."
                    )
                if int(books[0]["NumCanBorrow"] or 0) <= 0:
                    log_operation("BORROW_FAILED", sid, f"Book {bid}: insufficient stock")
                    return False, (
                        f"Insufficient stock: '{title}' has no copies available. "
                        "You may place a reservation instead."
                    )
                limit = MAX_BORROW_ADMIN if is_admin else MAX_BORROW_REGULAR
                total = fetch_dicts(
                    conn,
                    "SELECT COUNT(*) AS cnt FROM user_book WHERE StudentId = ? AND BorrowState = 1",
                    (sid,),
                )[0]["cnt"]
                if total >= limit:
                    log_operation("BORROW_FAILED", sid, f"Book {bid}: borrowing limit {limit} reached")
                    return False, f"Borrowing limit reached: you may hold at most {limit} books at a time."
                borrow_day = _today()
                conn.execute(
                    "INSERT INTO user_book (StudentId, BookId, BorrowTime, ReturnTime, BorrowState, BookingState) "
                    "VALUES (?, ?, ?, NULL, 1, 0)",
                    (sid, bid, borrow_day),
                )
                conn.execute(
                    "UPDATE book SET NumCanBorrow = NumCanBorrow - 1, UpdateTime = CURRENT_TIMESTAMP WHERE BookId = ?",
                    (bid,),
                )
        except DatabaseError as exc:
            log_operation("BORROW_FAILED", sid, f"Book {bid}: database error")
            return False, str(exc)
        log_operation("BORROW", sid, f"Borrowed book {bid} ('{title}')")
        return True, f"Borrowing successful! '{title}' (ID: {bid}) borrowed on {borrow_day}, due {_due_date(borrow_day)}."

    def return_book(self, student_id, book_id):
        sid, bid = _clean(student_id), _clean(book_id)
        error = self._validate_ids(sid, bid)
        if error:
            return False, error
        waiting_note = ""
        try:
            with db_manager.transaction() as conn:
                loans = fetch_dicts(
                    conn,
                    "SELECT RecordId FROM user_book WHERE StudentId = ? AND BookId = ? AND BorrowState = 1 "
                    "ORDER BY BorrowTime, RecordId LIMIT 1",
                    (sid, bid),
                )
                if not loans:
                    return False, "No active loan of this book was found for this student ID."
                title = fetch_dicts(conn, "SELECT BookName FROM book WHERE BookId = ?", (bid,))[0]["BookName"]
                conn.execute(
                    "UPDATE user_book SET BorrowState = 0, ReturnTime = ?, UpdateTime = CURRENT_TIMESTAMP WHERE RecordId = ?",
                    (_today(), loans[0]["RecordId"]),
                )
                conn.execute(
                    "UPDATE book SET NumCanBorrow = NumCanBorrow + 1, UpdateTime = CURRENT_TIMESTAMP WHERE BookId = ?",
                    (bid,),
                )
                # Automatically hand the returned copy to the first person in the reservation queue.
                waiting = fetch_dicts(
                    conn,
                    "SELECT RecordId, StudentId FROM user_book WHERE BookId = ? AND BookingState > 0 "
                    "AND BorrowState = 0 AND ReturnTime IS NULL ORDER BY BookingState, RecordId LIMIT 1",
                    (bid,),
                )
                if waiting:
                    next_user = waiting[0]["StudentId"]
                    conn.execute(
                        "UPDATE user_book SET BorrowState = 1, BookingState = 0, BorrowTime = ?, "
                        "UpdateTime = CURRENT_TIMESTAMP WHERE RecordId = ?",
                        (_today(), waiting[0]["RecordId"]),
                    )
                    conn.execute(
                        "UPDATE book SET NumCanBorrow = NumCanBorrow - 1, NumBookinged = NumBookinged - 1, "
                        "UpdateTime = CURRENT_TIMESTAMP WHERE BookId = ?",
                        (bid,),
                    )
                    conn.execute(
                        "UPDATE user_book SET BookingState = BookingState - 1 WHERE BookId = ? "
                        "AND BookingState > 0 AND BorrowState = 0 AND ReturnTime IS NULL",
                        (bid,),
                    )
                    waiting_note = f" The copy was assigned to the next reservation holder ({next_user})."
        except DatabaseError as exc:
            return False, str(exc)
        log_operation("RETURN", sid, f"Returned book {bid} ('{title}')")
        return True, f"Return successful! '{title}' has been returned.{waiting_note}"

    def reserve_book(self, student_id, book_id):
        sid, bid = _clean(student_id), _clean(book_id)
        error = self._validate_ids(sid, bid)
        if error:
            return False, error
        try:
            with db_manager.transaction() as conn:
                books = fetch_dicts(
                    conn,
                    "SELECT BookName, NumStorage, NumCanBorrow, NumBookinged FROM book WHERE BookId = ?",
                    (bid,),
                )
                if not books:
                    return False, f"Book '{bid}' does not exist."
                book = books[0]
                title = book["BookName"]
                if int(book["NumCanBorrow"] or 0) > 0:
                    return False, f"'{title}' is currently available. Please borrow it directly instead of reserving."
                existing = fetch_dicts(
                    conn,
                    "SELECT BookingState FROM user_book WHERE StudentId = ? AND BookId = ? "
                    "AND BookingState > 0 AND BorrowState = 0 AND ReturnTime IS NULL",
                    (sid, bid),
                )
                if existing:
                    return False, f"You already hold reservation number {existing[0]['BookingState']} for '{title}'."
                if int(book["NumBookinged"] or 0) >= int(book["NumStorage"] or 0):
                    return False, f"The reservation queue for '{title}' is full (limited to the stock quantity)."
                queue_no = fetch_dicts(
                    conn,
                    "SELECT COALESCE(MAX(BookingState), 0) + 1 AS q FROM user_book WHERE BookId = ? "
                    "AND BookingState > 0 AND BorrowState = 0 AND ReturnTime IS NULL",
                    (bid,),
                )[0]["q"]
                conn.execute(
                    "INSERT INTO user_book (StudentId, BookId, BorrowTime, ReturnTime, BorrowState, BookingState) "
                    "VALUES (?, ?, ?, NULL, 0, ?)",
                    (sid, bid, _today(), queue_no),
                )
                conn.execute(
                    "UPDATE book SET NumBookinged = NumBookinged + 1, UpdateTime = CURRENT_TIMESTAMP WHERE BookId = ?",
                    (bid,),
                )
        except DatabaseError as exc:
            return False, str(exc)
        log_operation("RESERVE", sid, f"Reserved book {bid} at queue position {queue_no}")
        return True, f"Reservation successful! You are number {queue_no} in the queue for '{title}'."

    def get_user_history(self, student_id):
        sid = _clean(student_id)
        try:
            current = db_manager.execute_query(
                f"{_SELECT_HISTORY} WHERE ub.StudentId = ? AND ub.BorrowState = 1 ORDER BY ub.BorrowTime, ub.RecordId",
                (sid,),
            )
            reservations = db_manager.execute_query(
                f"{_SELECT_HISTORY} WHERE ub.StudentId = ? AND ub.BookingState > 0 AND ub.BorrowState = 0 "
                "AND ub.ReturnTime IS NULL ORDER BY ub.BookingState",
                (sid,),
            )
            returned = db_manager.execute_query(
                f"{_SELECT_HISTORY} WHERE ub.StudentId = ? AND ub.ReturnTime IS NOT NULL "
                "ORDER BY ub.ReturnTime DESC, ub.RecordId DESC",
                (sid,),
            )
        except DatabaseError as exc:
            log_error("HISTORY", str(exc))
            return None
        return {"current": current, "reservations": reservations, "returned": returned}

    def get_all_active_loans(self):
        try:
            return db_manager.execute_query(
                f"{_SELECT_HISTORY} WHERE ub.BorrowState = 1 ORDER BY ub.BorrowTime, ub.RecordId"
            )
        except DatabaseError:
            return []

    def get_book_status(self, book_id):
        bid = _clean(book_id)
        try:
            books = db_manager.execute_query("SELECT * FROM book WHERE BookId = ?", (bid,))
            if not books:
                return None
            loans = db_manager.execute_query(
                "SELECT StudentId, BorrowTime FROM user_book WHERE BookId = ? AND BorrowState = 1 ORDER BY BorrowTime",
                (bid,),
            )
            reservations = db_manager.execute_query(
                "SELECT StudentId, BookingState FROM user_book WHERE BookId = ? AND BookingState > 0 "
                "AND BorrowState = 0 AND ReturnTime IS NULL ORDER BY BookingState",
                (bid,),
            )
            history_count = db_manager.execute_query(
                "SELECT COUNT(*) AS cnt FROM user_book WHERE BookId = ? AND (BorrowState = 1 OR ReturnTime IS NOT NULL)",
                (bid,),
            )[0]["cnt"]
        except DatabaseError as exc:
            log_error("BOOK_STATUS", str(exc))
            return None
        return {"book": books[0], "active_loans": loans, "reservations": reservations, "history_count": history_count}


borrow_service = BorrowService()
