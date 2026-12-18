"""Circulation service: borrowing, returning, reservations and queries."""
import datetime as dt

from config.settings import (
    LOAN_PERIOD_DAYS,
    MAX_BORROW_ADMIN,
    MAX_BORROW_REGULAR,
    MAX_SAME_BOOK_BORROW,
)
from models.entities import Book
from services.auth_service import auth_service
from services.common import clean, current_actor_id
from utils.database import DatabaseError, db_manager
from utils.logger import log_operation
from utils.validators import validator

BASE_RECORD_SQL = (
    "SELECT ub.LoanId, ub.StudentId, u.Name AS StudentName, ub.BookId, b.BookName, "
    "ub.BorrowTime, ub.ReturnTime, ub.BorrowState, ub.BookingState, ub.CreateTime AS ReservedAt "
    "FROM user_book ub "
    "JOIN user u ON u.StudentId = ub.StudentId "
    "JOIN book b ON b.BookId = ub.BookId "
)
ACTIVE_LOANS_SQL = BASE_RECORD_SQL + "WHERE ub.BorrowState = 1 ORDER BY ub.BorrowTime, ub.LoanId"
OVERDUE_LOANS_SQL = (
    BASE_RECORD_SQL + "WHERE ub.BorrowState = 1 AND ub.BorrowTime < ? ORDER BY ub.BorrowTime, ub.LoanId"
)
RESERVATION_QUEUE_SQL = (
    BASE_RECORD_SQL + "WHERE ub.BorrowState = 0 AND ub.BookingState > 0 ORDER BY ub.BookId, ub.BookingState"
)
BOOK_LOANS_SQL = BASE_RECORD_SQL + "WHERE ub.BookId = ? AND ub.BorrowState = 1 ORDER BY ub.BorrowTime, ub.LoanId"
BOOK_RESERVATIONS_SQL = (
    BASE_RECORD_SQL + "WHERE ub.BookId = ? AND ub.BorrowState = 0 AND ub.BookingState > 0 ORDER BY ub.BookingState"
)


def _validate_pair(student_id, book_id):
    sid = clean(student_id)
    bid = clean(book_id)
    ok, error = validator.validate_student_id(sid)
    if not ok:
        return sid, bid, error
    ok, error = validator.validate_book_id(bid)
    if not ok:
        return sid, bid, error
    return sid, bid, None


def _one(conn, sql, params=()):
    row = conn.execute(sql, params).fetchone()
    return dict(row) if row is not None else None


def _scalar(conn, sql, params=()):
    return int(conn.execute(sql, params).fetchone()[0])


def _pending_reservation(conn, sid, bid):
    return _one(
        conn,
        "SELECT * FROM user_book WHERE StudentId = ? AND BookId = ? AND BorrowState = 0 AND BookingState > 0",
        (sid, bid),
    )


def _remove_reservation(conn, sid, bid):
    """Delete a pending reservation, renumber the queue and update the counter."""
    conn.execute(
        "DELETE FROM user_book WHERE StudentId = ? AND BookId = ? AND BorrowState = 0 AND BookingState > 0",
        (sid, bid),
    )
    remaining = conn.execute(
        "SELECT LoanId FROM user_book WHERE BookId = ? AND BorrowState = 0 AND BookingState > 0 "
        "ORDER BY BookingState, LoanId",
        (bid,),
    ).fetchall()
    for position, row in enumerate(remaining, start=1):
        conn.execute("UPDATE user_book SET BookingState = ? WHERE LoanId = ?", (position, row["LoanId"]))
    conn.execute("UPDATE book SET NumBookinged = ? WHERE BookId = ?", (len(remaining), bid))


def _with_due_date(rows):
    result = []
    for row in rows:
        item = dict(row)
        try:
            borrowed = dt.date.fromisoformat(str(row["BorrowTime"]))
            item["DueDate"] = (borrowed + dt.timedelta(days=LOAN_PERIOD_DAYS)).isoformat()
        except (TypeError, ValueError):
            item["DueDate"] = ""
        result.append(item)
    return result


class BorrowService:
    """Implements circulation business rules. Each write runs in a transaction."""

    # ------------------------------------------------------------------ borrow
    def borrow_book(self, student_id, book_id):
        if auth_service.current_user is None:
            return False, "Please log in before borrowing books."
        sid, bid, error = _validate_pair(student_id, book_id)
        if error:
            return False, error
        try:
            with db_manager.transaction() as conn:
                result = self._borrow_in_tx(conn, sid, bid)
        except DatabaseError as exc:
            return False, str(exc)
        return result

    def _borrow_in_tx(self, conn, sid, bid):
        user = _one(conn, "SELECT * FROM user WHERE StudentId = ?", (sid,))
        if user is None:
            return False, "Student ID not found. Please register first."
        book = _one(conn, "SELECT * FROM book WHERE BookId = ?", (bid,))
        if book is None:
            return False, "Book ID not found."

        same_book = _scalar(
            conn,
            "SELECT COUNT(*) FROM user_book WHERE StudentId = ? AND BookId = ? AND BorrowState = 1",
            (sid, bid),
        )
        if same_book >= MAX_SAME_BOOK_BORROW:
            return False, "This book has already been borrowed by you and cannot be borrowed twice."

        limit = MAX_BORROW_ADMIN if int(user["IsAdmin"] or 0) == 1 else MAX_BORROW_REGULAR
        total = _scalar(conn, "SELECT COUNT(*) FROM user_book WHERE StudentId = ? AND BorrowState = 1", (sid,))
        if total >= limit:
            return False, f"Borrowing limit reached: you may hold at most {limit} books at a time."

        available = int(book["NumCanBorrow"])
        if available <= 0:
            return False, (
                f"Insufficient stock: no copies of '{book['BookName']}' are available. "
                "You may reserve it instead."
            )

        reservation = _pending_reservation(conn, sid, bid)
        if reservation is None and available <= int(book["NumBookinged"]):
            return False, (
                "All available copies are reserved for users in the queue. "
                "Please reserve the book instead."
            )
        if reservation is not None:
            _remove_reservation(conn, sid, bid)

        today = dt.date.today()
        conn.execute(
            "INSERT INTO user_book (StudentId, BookId, BorrowTime, ReturnTime, BorrowState, BookingState) "
            "VALUES (?, ?, ?, NULL, 1, 0)",
            (sid, bid, today.isoformat()),
        )
        conn.execute(
            "UPDATE book SET NumCanBorrow = NumCanBorrow - 1, UpdateTime = CURRENT_TIMESTAMP WHERE BookId = ?",
            (bid,),
        )
        due = today + dt.timedelta(days=LOAN_PERIOD_DAYS)
        log_operation("borrow_book", sid, f"book_id={bid} due={due.isoformat()}")
        return True, (
            f"Borrowed '{book['BookName']}' successfully. Borrow date: {today.isoformat()}. "
            f"Due date: {due.isoformat()}."
        )

    # ------------------------------------------------------------------ return
    def return_book(self, student_id, book_id):
        sid, bid, error = _validate_pair(student_id, book_id)
        if error:
            return False, error
        try:
            with db_manager.transaction() as conn:
                result = self._return_in_tx(conn, sid, bid)
        except DatabaseError as exc:
            return False, str(exc)
        return result

    def _return_in_tx(self, conn, sid, bid):
        loan = _one(
            conn,
            "SELECT * FROM user_book WHERE StudentId = ? AND BookId = ? AND BorrowState = 1 "
            "ORDER BY BorrowTime, LoanId LIMIT 1",
            (sid, bid),
        )
        if loan is None:
            return False, "No active loan of this book was found for this student ID."
        book = _one(conn, "SELECT * FROM book WHERE BookId = ?", (bid,))
        today = dt.date.today()
        conn.execute(
            "UPDATE user_book SET ReturnTime = ?, BorrowState = 0, UpdateTime = CURRENT_TIMESTAMP WHERE LoanId = ?",
            (today.isoformat(), loan["LoanId"]),
        )
        conn.execute(
            "UPDATE book SET NumCanBorrow = MIN(NumCanBorrow + 1, NumStorage), "
            "UpdateTime = CURRENT_TIMESTAMP WHERE BookId = ?",
            (bid,),
        )
        title = book["BookName"] if book else bid
        message = f"Returned '{title}' successfully. Return date: {today.isoformat()}."
        try:
            borrowed = dt.date.fromisoformat(str(loan["BorrowTime"]))
            overdue_days = (today - borrowed).days - LOAN_PERIOD_DAYS
            if overdue_days > 0:
                message += f" Note: the book was returned {overdue_days} day(s) overdue."
        except (TypeError, ValueError):
            pass
        next_in_queue = _one(
            conn,
            "SELECT StudentId FROM user_book WHERE BookId = ? AND BorrowState = 0 AND BookingState > 0 "
            "ORDER BY BookingState, LoanId LIMIT 1",
            (bid,),
        )
        if next_in_queue is not None:
            notified = next_in_queue["StudentId"]
            message += f" Reservation notice: student {notified} is first in the queue and has been notified."
            log_operation("reservation_notify", notified, f"book_id={bid} available")
        log_operation("return_book", sid, f"book_id={bid}")
        return True, message

    # ------------------------------------------------------------ reservation
    def reserve_book(self, student_id, book_id):
        sid, bid, error = _validate_pair(student_id, book_id)
        if error:
            return False, error
        try:
            with db_manager.transaction() as conn:
                result = self._reserve_in_tx(conn, sid, bid)
        except DatabaseError as exc:
            return False, str(exc)
        return result

    def _reserve_in_tx(self, conn, sid, bid):
        user = _one(conn, "SELECT StudentId FROM user WHERE StudentId = ?", (sid,))
        if user is None:
            return False, "Student ID not found. Please register first."
        book = _one(conn, "SELECT * FROM book WHERE BookId = ?", (bid,))
        if book is None:
            return False, "Book ID not found."
        existing = _pending_reservation(conn, sid, bid)
        if existing is not None:
            return False, f"You already hold queue number {existing['BookingState']} for this book."
        available = int(book["NumCanBorrow"])
        booked = int(book["NumBookinged"])
        storage = int(book["NumStorage"])
        if available > booked:
            return False, "This book is currently available. Please borrow it directly instead of reserving."
        if booked >= storage:
            return False, "The reservation queue is full (reservations cannot exceed the stock quantity)."
        queue_number = booked + 1
        today = dt.date.today().isoformat()
        conn.execute(
            "INSERT INTO user_book (StudentId, BookId, BorrowTime, ReturnTime, BorrowState, BookingState) "
            "VALUES (?, ?, ?, NULL, 0, ?)",
            (sid, bid, today, queue_number),
        )
        conn.execute(
            "UPDATE book SET NumBookinged = NumBookinged + 1, UpdateTime = CURRENT_TIMESTAMP WHERE BookId = ?",
            (bid,),
        )
        log_operation("reserve_book", sid, f"book_id={bid} queue={queue_number}")
        return True, (
            f"Reservation successful for '{book['BookName']}'. Your queue number is {queue_number}."
        )

    def cancel_reservation(self, student_id, book_id):
        sid, bid, error = _validate_pair(student_id, book_id)
        if error:
            return False, error
        try:
            with db_manager.transaction() as conn:
                if _pending_reservation(conn, sid, bid) is None:
                    return False, "No pending reservation was found for this student and book."
                _remove_reservation(conn, sid, bid)
                log_operation("cancel_reservation", sid, f"book_id={bid}")
        except DatabaseError as exc:
            return False, str(exc)
        return True, "Reservation cancelled. The queue has been updated."

    # ---------------------------------------------------------------- queries
    def get_user_records(self, student_id):
        """Return {'borrowed', 'reservations', 'history'} lists, or None on failure."""
        sid = clean(student_id)
        try:
            rows = db_manager.execute_query(
                "SELECT ub.*, b.BookName AS BookName FROM user_book ub "
                "JOIN book b ON b.BookId = ub.BookId WHERE ub.StudentId = ? "
                "ORDER BY ub.BorrowTime DESC, ub.LoanId DESC",
                (sid,),
            )
        except DatabaseError:
            return None
        borrowed = [r for r in rows if int(r["BorrowState"] or 0) == 1]
        reservations = [r for r in rows if int(r["BorrowState"] or 0) == 0 and int(r["BookingState"] or 0) > 0]
        history = [r for r in rows if int(r["BorrowState"] or 0) == 0 and int(r["BookingState"] or 0) == 0]
        return {
            "borrowed": _with_due_date(borrowed),
            "reservations": reservations,
            "history": history,
        }

    def get_active_loans(self):
        return self._query(ACTIVE_LOANS_SQL)

    def get_overdue_loans(self):
        cutoff = (dt.date.today() - dt.timedelta(days=LOAN_PERIOD_DAYS)).isoformat()
        return self._query(OVERDUE_LOANS_SQL, (cutoff,))

    def get_reservation_queue(self):
        return self._query(RESERVATION_QUEUE_SQL)

    def count_active_loans(self):
        try:
            return int(db_manager.execute_query(
                "SELECT COUNT(*) AS c FROM user_book WHERE BorrowState = 1")[0]["c"])
        except DatabaseError:
            return 0

    def count_reservations(self):
        try:
            return int(db_manager.execute_query(
                "SELECT COUNT(*) AS c FROM user_book WHERE BorrowState = 0 AND BookingState > 0")[0]["c"])
        except DatabaseError:
            return 0

    def get_book_status(self, book_id):
        """Return {'book', 'loans', 'reservations'} or None if the book does not exist."""
        bid = clean(book_id)
        try:
            rows = db_manager.execute_query("SELECT * FROM book WHERE BookId = ?", (bid,))
            if not rows:
                return None
            loans = db_manager.execute_query(BOOK_LOANS_SQL, (bid,))
            reservations = db_manager.execute_query(BOOK_RESERVATIONS_SQL, (bid,))
        except DatabaseError:
            return None
        return {"book": Book.from_row(rows[0]), "loans": loans, "reservations": reservations}

    def _query(self, sql, params=()):
        try:
            return db_manager.execute_query(sql, params)
        except DatabaseError:
            return []


borrow_service = BorrowService()
