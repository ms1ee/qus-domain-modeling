"""Circulation service: borrowing, returning, reserving and cancelling reservations."""
from datetime import date, timedelta

from config.settings import LOAN_LIMIT, LOAN_PERIOD_DAYS
from services.auth_service import auth_service
from utils.database import db_manager, exec_stmt, fetch_rows
from utils.errors import BusinessError, DatabaseError
from utils.logger import log_operation
from utils.validators import validator


def remove_reservation_in_conn(conn, student_id, book_id) -> bool:
    """Remove a user's reservation inside an open transaction and renumber the queue."""
    rows = fetch_rows(
        conn,
        "SELECT RecordId, BookingState FROM user_book "
        "WHERE StudentId = ? AND BookId = ? AND BorrowState = 0 AND BookingState > 0",
        (student_id, book_id),
    )
    if not rows:
        return False
    record_id = rows[0]["RecordId"]
    position = rows[0]["BookingState"]
    exec_stmt(conn, "DELETE FROM user_book WHERE RecordId = ?", (record_id,))
    exec_stmt(
        conn,
        "UPDATE user_book SET BookingState = BookingState - 1, UpdateTime = CURRENT_TIMESTAMP "
        "WHERE BookId = ? AND BorrowState = 0 AND BookingState > ?",
        (book_id, position),
    )
    exec_stmt(
        conn,
        "UPDATE book SET NumBookinged = NumBookinged - 1, UpdateTime = CURRENT_TIMESTAMP "
        "WHERE BookId = ? AND NumBookinged > 0",
        (book_id,),
    )
    return True


def _count(conn, sql, params=()):
    rows = fetch_rows(conn, sql, params)
    return int(rows[0]["cnt"] or 0) if rows else 0


def _require_user_and_book(conn, student_id, book_id):
    if not fetch_rows(conn, "SELECT StudentId FROM user WHERE StudentId = ?", (student_id,)):
        raise BusinessError("User not found. Please check the student ID.")
    rows = fetch_rows(conn, "SELECT * FROM book WHERE BookId = ?", (book_id,))
    if not rows:
        raise BusinessError("Book not found. Please check the book ID.")
    return rows[0]


def _borrow_op(conn, student_id, book_id):
    book = _require_user_and_book(conn, student_id, book_id)
    active = _count(
        conn,
        "SELECT COUNT(*) AS cnt FROM user_book WHERE StudentId = ? AND BorrowState = 1",
        (student_id,),
    )
    if active >= LOAN_LIMIT:
        raise BusinessError(
            f"Borrowing limit reached ({LOAN_LIMIT} books). Please return a book before borrowing another."
        )
    if _count(
        conn,
        "SELECT COUNT(*) AS cnt FROM user_book WHERE StudentId = ? AND BookId = ? AND BorrowState = 1",
        (student_id, book_id),
    ):
        raise BusinessError("You have already borrowed this book and cannot borrow it again until it is returned.")

    reserved = fetch_rows(
        conn,
        "SELECT BookingState FROM user_book WHERE StudentId = ? AND BookId = ? "
        "AND BorrowState = 0 AND BookingState > 0",
        (student_id, book_id),
    )
    if reserved:
        position = reserved[0]["BookingState"]
        ahead = _count(
            conn,
            "SELECT COUNT(*) AS cnt FROM user_book WHERE BookId = ? AND BorrowState = 0 "
            "AND BookingState > 0 AND BookingState < ?",
            (book_id, position),
        )
    else:
        ahead = int(book["NumBookinged"] or 0)

    if int(book["NumCanBorrow"] or 0) <= ahead or int(book["NumStorage"] or 0) <= 0:
        raise BusinessError(
            "Insufficient stock: this book is currently unavailable. You may reserve it instead."
        )

    if reserved:
        remove_reservation_in_conn(conn, student_id, book_id)

    updated = exec_stmt(
        conn,
        "UPDATE book SET NumStorage = NumStorage - 1, NumCanBorrow = NumCanBorrow - 1, "
        "UpdateTime = CURRENT_TIMESTAMP WHERE BookId = ? AND NumCanBorrow > 0 AND NumStorage > 0",
        (book_id,),
    )
    if updated == 0:
        raise BusinessError("Insufficient stock: this book is currently unavailable.")

    today = date.today()
    exec_stmt(
        conn,
        "INSERT INTO user_book (StudentId, BookId, BorrowTime, ReturnTime, BorrowState, BookingState) "
        "VALUES (?, ?, ?, NULL, 1, 0)",
        (student_id, book_id, today.isoformat()),
    )
    due = today + timedelta(days=LOAN_PERIOD_DAYS)
    return book["BookName"], due.isoformat()


def _return_op(conn, student_id, book_id):
    _require_user_and_book(conn, student_id, book_id)
    rows = fetch_rows(
        conn,
        "SELECT RecordId FROM user_book WHERE StudentId = ? AND BookId = ? AND BorrowState = 1 "
        "ORDER BY BorrowTime, RecordId LIMIT 1",
        (student_id, book_id),
    )
    if not rows:
        raise BusinessError("No active loan of this book was found for this student.")
    today = date.today().isoformat()
    exec_stmt(
        conn,
        "UPDATE user_book SET ReturnTime = ?, BorrowState = 0, UpdateTime = CURRENT_TIMESTAMP WHERE RecordId = ?",
        (today, rows[0]["RecordId"]),
    )
    exec_stmt(
        conn,
        "UPDATE book SET NumStorage = NumStorage + 1, NumCanBorrow = NumCanBorrow + 1, "
        "UpdateTime = CURRENT_TIMESTAMP WHERE BookId = ?",
        (book_id,),
    )
    notice = None
    next_rows = fetch_rows(
        conn,
        "SELECT StudentId, BookingState FROM user_book WHERE BookId = ? AND BorrowState = 0 "
        "AND BookingState > 0 ORDER BY BookingState LIMIT 1",
        (book_id,),
    )
    if next_rows:
        notice = (
            f"Notice: student {next_rows[0]['StudentId']} is first in the reservation queue "
            f"(position {next_rows[0]['BookingState']}) and has been notified."
        )
    return today, notice


def _reserve_op(conn, student_id, book_id):
    book = _require_user_and_book(conn, student_id, book_id)
    if _count(
        conn,
        "SELECT COUNT(*) AS cnt FROM user_book WHERE StudentId = ? AND BookId = ? AND BorrowState = 1",
        (student_id, book_id),
    ):
        raise BusinessError("You currently have this book on loan.")
    existing = fetch_rows(
        conn,
        "SELECT BookingState FROM user_book WHERE StudentId = ? AND BookId = ? "
        "AND BorrowState = 0 AND BookingState > 0",
        (student_id, book_id),
    )
    if existing:
        raise BusinessError(
            f"You are already in the reservation queue (position {existing[0]['BookingState']})."
        )
    if int(book["NumCanBorrow"] or 0) > int(book["NumBookinged"] or 0):
        raise BusinessError("This book is currently available. Please borrow it instead of reserving.")
    loans = _count(
        conn,
        "SELECT COUNT(*) AS cnt FROM user_book WHERE BookId = ? AND BorrowState = 1",
        (book_id,),
    )
    if int(book["NumBookinged"] or 0) >= loans:
        raise BusinessError("The reservation queue for this book is full.")
    position = int(book["NumBookinged"] or 0) + 1
    exec_stmt(
        conn,
        "INSERT INTO user_book (StudentId, BookId, BorrowTime, ReturnTime, BorrowState, BookingState) "
        "VALUES (?, ?, ?, NULL, 0, ?)",
        (student_id, book_id, date.today().isoformat(), position),
    )
    exec_stmt(
        conn,
        "UPDATE book SET NumBookinged = NumBookinged + 1, UpdateTime = CURRENT_TIMESTAMP WHERE BookId = ?",
        (book_id,),
    )
    return position


def _cancel_op(conn, student_id, book_id):
    _require_user_and_book(conn, student_id, book_id)
    if not remove_reservation_in_conn(conn, student_id, book_id):
        raise BusinessError("You have no reservation for this book.")


def _check_ids(student_id, book_id):
    ok, message = validator.validate_student_id(student_id)
    if not ok:
        return False, message
    return validator.validate_book_id(book_id)


def _check_session(student_id):
    """Require a logged-in session; non-admin users may only act on their own account."""
    current = auth_service.current_user
    if current is None:
        return False, "You must be logged in before borrowing books. Please log in first."
    if not current.is_admin and str(current.studentId) != str(student_id).strip():
        return False, "You can only borrow books for your own account."
    return True, ""


class BorrowService:
    """Business operations for circulation."""

    def borrow_book(self, student_id, book_id):
        """Borrow a book. Returns (bool success, str message)."""
        ok, message = _check_session(student_id)
        if not ok:
            return False, message
        ok, message = _check_ids(student_id, book_id)
        if not ok:
            return False, message
        sid, bid = str(student_id).strip(), str(book_id).strip()
        try:
            title, due = db_manager.run_in_transaction(_borrow_op, sid, bid)
        except (BusinessError, DatabaseError) as exc:
            return False, str(exc)
        log_operation("borrow", sid, f"book={bid}")
        return True, (
            f"Borrowing successful! '{title}' (ID {bid}) is due on {due}. "
            f"Loan period: {LOAN_PERIOD_DAYS} days."
        )

    def return_book(self, student_id, book_id):
        """Return a borrowed book. Returns (bool success, str message)."""
        ok, message = _check_ids(student_id, book_id)
        if not ok:
            return False, message
        sid, bid = str(student_id).strip(), str(book_id).strip()
        try:
            returned_on, notice = db_manager.run_in_transaction(_return_op, sid, bid)
        except (BusinessError, DatabaseError) as exc:
            return False, str(exc)
        log_operation("return", sid, f"book={bid}")
        message = f"Return successful! Book {bid} was returned on {returned_on}. Stock has been updated."
        if notice:
            message += " " + notice
        return True, message

    def reserve_book(self, student_id, book_id):
        """Join the reservation queue for an unavailable book. Returns (bool, message with queue number)."""
        ok, message = _check_ids(student_id, book_id)
        if not ok:
            return False, message
        sid, bid = str(student_id).strip(), str(book_id).strip()
        try:
            position = db_manager.run_in_transaction(_reserve_op, sid, bid)
        except (BusinessError, DatabaseError) as exc:
            return False, str(exc)
        log_operation("reserve", sid, f"book={bid} queue={position}")
        return True, f"Reservation successful! Your queue number is {position}."

    def cancel_reservation(self, student_id, book_id):
        """Cancel a reservation. Returns (bool success, str message)."""
        ok, message = _check_ids(student_id, book_id)
        if not ok:
            return False, message
        sid, bid = str(student_id).strip(), str(book_id).strip()
        try:
            db_manager.run_in_transaction(_cancel_op, sid, bid)
        except (BusinessError, DatabaseError) as exc:
            return False, str(exc)
        log_operation("cancel_reservation", sid, f"book={bid}")
        return True, "Reservation cancelled. Later reservations have moved up in the queue."


borrow_service = BorrowService()
