"""Circulation operations: borrowing, returning, reserving and cancelling reservations."""
from datetime import date, datetime, timedelta

from config.settings import (LOAN_PERIOD_DAYS, MAX_BORROW_ADMIN, MAX_BORROW_REGULAR,
                             MAX_COPIES_PER_USER)
from models.entities import Book
from services.auth_service import auth_service
from utils.database import DatabaseError, db_manager, fetch_all
from utils.logger import log_operation
from utils.validators import validator


def _today_text() -> str:
    return date.today().isoformat()


def _count(conn, sql: str, params=()) -> int:
    rows = fetch_all(conn, sql, params)
    return int(rows[0]["cnt"]) if rows else 0


def _normalize_ids(student_id, book_id):
    """Returns (student_id, book_id, error_message). error_message is empty on success."""
    sid = "" if student_id is None else str(student_id).strip()
    bid = "" if book_id is None else str(book_id).strip()
    ok, err = validator.validate_student_id(sid)
    if not ok:
        return "", "", err
    ok, err = validator.validate_book_id(bid)
    if not ok:
        return "", "", err
    return sid, bid, ""


def _parse_date(text):
    if not text:
        return None
    try:
        return datetime.strptime(str(text)[:10], "%Y-%m-%d").date()
    except ValueError:
        return None


def _days_late(borrow_time) -> int:
    start = _parse_date(borrow_time)
    if start is None:
        return 0
    due = start + timedelta(days=LOAN_PERIOD_DAYS)
    return max(0, (date.today() - due).days)


def remove_reservation(conn, student_id: str, book_id: str) -> bool:
    """Remove a user's queued reservation and renumber the rest of the queue.

    Must be called inside a transaction. Returns True if a reservation was removed.
    """
    rows = fetch_all(
        conn,
        "SELECT LoanId, BookingState FROM user_book "
        "WHERE StudentId = ? AND BookId = ? AND BorrowState = 0 AND BookingState > 0",
        (student_id, book_id),
    )
    if not rows:
        return False
    position = int(rows[0]["BookingState"])
    conn.execute("DELETE FROM user_book WHERE LoanId = ?", (rows[0]["LoanId"],))
    conn.execute(
        "UPDATE user_book SET BookingState = BookingState - 1, UpdateTime = CURRENT_TIMESTAMP "
        "WHERE BookId = ? AND BorrowState = 0 AND BookingState > ?",
        (book_id, position),
    )
    conn.execute(
        "UPDATE book SET NumBookinged = CASE WHEN NumBookinged > 0 THEN NumBookinged - 1 ELSE 0 END, "
        "UpdateTime = CURRENT_TIMESTAMP WHERE BookId = ?",
        (book_id,),
    )
    return True


class BorrowService:
    """Borrow, return and reservation business rules."""

    def borrow_book(self, student_id, book_id):
        """Borrow one copy. The borrower must be logged in.

        Regular users may only borrow for their own student ID; administrators may
        borrow for any registered student ID. Returns (bool success, str message).
        """
        sid, bid, error = _normalize_ids(student_id, book_id)
        if error:
            return False, error

        current = auth_service.current_user
        if current is None:
            log_operation("borrow_denied", "anonymous", f"not logged in; book={bid}")
            return False, "You must log in before borrowing a book."
        if not current.is_administrator and current.student_id != sid:
            log_operation("borrow_denied", current.student_id,
                          f"attempted to borrow for student={sid}; book={bid}")
            return False, "You can only borrow books for your own student ID."

        today = _today_text()
        due = (date.today() + timedelta(days=LOAN_PERIOD_DAYS)).isoformat()
        try:
            with db_manager.transaction() as conn:
                books = fetch_all(conn, "SELECT * FROM book WHERE BookId = ?", (bid,))
                if not books:
                    return False, f"No book with ID '{bid}' exists in the library."
                book = Book.from_row(books[0])

                same_book = _count(
                    conn,
                    "SELECT COUNT(*) AS cnt FROM user_book "
                    "WHERE StudentId = ? AND BookId = ? AND BorrowState = 1",
                    (sid, bid),
                )
                if same_book >= MAX_COPIES_PER_USER:
                    log_operation("borrow_denied", sid, f"duplicate borrow; book={bid}")
                    return False, (f"The book '{book.book_name}' is already borrowed by the current user "
                                   f"({same_book} copies, maximum {MAX_COPIES_PER_USER}).")

                user_rows = fetch_all(conn, "SELECT IsAdmin FROM user WHERE StudentId = ?", (sid,))
                is_admin = bool(user_rows) and int(user_rows[0]["IsAdmin"] or 0) == 1
                limit = MAX_BORROW_ADMIN if is_admin else MAX_BORROW_REGULAR
                total = _count(
                    conn,
                    "SELECT COUNT(*) AS cnt FROM user_book WHERE StudentId = ? AND BorrowState = 1",
                    (sid,),
                )
                if total >= limit:
                    log_operation("borrow_denied", sid, f"borrowing limit reached; book={bid}")
                    return False, (f"Borrowing limit reached: you already hold {total} book(s) "
                                   f"(maximum {limit}). Return a book before borrowing another.")

                if book.num_storage <= 0 or book.num_can_borrow <= 0:
                    log_operation("borrow_denied", sid, f"insufficient stock; book={bid}")
                    return False, (f"Insufficient stock: '{book.book_name}' has no copies available. "
                                   "You can reserve it instead.")

                conn.execute(
                    "UPDATE book SET NumStorage = NumStorage - 1, NumCanBorrow = NumCanBorrow - 1, "
                    "UpdateTime = CURRENT_TIMESTAMP WHERE BookId = ?",
                    (bid,),
                )
                # A borrowing by a user who was waiting in the queue fulfils that reservation.
                remove_reservation(conn, sid, bid)
                conn.execute(
                    "INSERT INTO user_book (StudentId, BookId, BorrowTime, ReturnTime, BorrowState, BookingState) "
                    "VALUES (?, ?, ?, NULL, 1, 0)",
                    (sid, bid, today),
                )
        except DatabaseError:
            return False, "Borrowing failed because of a database error. No changes were made."

        log_operation("borrow_book", sid,
                      f"book={bid} title='{book.book_name}' borrowed={today} due={due}")
        return True, (f"Book '{book.book_name}' borrowed successfully. Borrow date: {today}. "
                      f"Due date: {due} (loan period {LOAN_PERIOD_DAYS} days).")

    def return_book(self, student_id, book_id):
        """Return one borrowed copy. Returns (bool success, str message)."""
        sid, bid, error = _normalize_ids(student_id, book_id)
        if error:
            return False, error
        today = _today_text()
        notice = ""
        late = 0
        try:
            with db_manager.transaction() as conn:
                loans = fetch_all(
                    conn,
                    "SELECT * FROM user_book WHERE StudentId = ? AND BookId = ? AND BorrowState = 1 "
                    "ORDER BY LoanId LIMIT 1",
                    (sid, bid),
                )
                if not loans:
                    return False, "No active loan of this book was found for the given student ID."
                loan = loans[0]
                conn.execute(
                    "UPDATE user_book SET BorrowState = 0, ReturnTime = ?, UpdateTime = CURRENT_TIMESTAMP "
                    "WHERE LoanId = ?",
                    (today, loan["LoanId"]),
                )
                conn.execute(
                    "UPDATE book SET NumStorage = NumStorage + 1, NumCanBorrow = NumCanBorrow + 1, "
                    "UpdateTime = CURRENT_TIMESTAMP WHERE BookId = ?",
                    (bid,),
                )
                late = _days_late(loan["BorrowTime"])
                next_rows = fetch_all(
                    conn,
                    "SELECT StudentId FROM user_book WHERE BookId = ? AND BorrowState = 0 "
                    "AND BookingState > 0 ORDER BY BookingState LIMIT 1",
                    (bid,),
                )
                if next_rows:
                    next_sid = next_rows[0]["StudentId"]
                    remove_reservation(conn, next_sid, bid)
                    notice = (f" Reservation queue: student {next_sid} (first in line) "
                              "has been notified that the book is available.")
                    log_operation("reservation_notice", "system",
                                  f"notified student={next_sid} book={bid}")
        except DatabaseError:
            return False, "Return failed because of a database error. No changes were made."

        log_operation("return_book", sid,
                      f"book={bid} returned={today} late_days={late}")
        message = f"Book returned successfully on {today}. Stock increased by 1.{notice}"
        if late > 0:
            message += f" Note: returned {late} day(s) after the due date."
        return True, message

    def reserve_book(self, student_id, book_id):
        """Join the reservation queue for an out-of-stock book. Returns (bool, message)."""
        sid, bid, error = _normalize_ids(student_id, book_id)
        if error:
            return False, error
        today = _today_text()
        try:
            with db_manager.transaction() as conn:
                books = fetch_all(conn, "SELECT * FROM book WHERE BookId = ?", (bid,))
                if not books:
                    return False, f"No book with ID '{bid}' exists in the library."
                book = Book.from_row(books[0])

                if book.num_storage > 0:
                    return False, ("Copies of this book are on the shelf now. "
                                   "Please borrow it directly instead of reserving.")

                active = _count(
                    conn,
                    "SELECT COUNT(*) AS cnt FROM user_book WHERE BookId = ? AND BorrowState = 1",
                    (bid,),
                )
                if active == 0:
                    return False, "This book has no copies in circulation to reserve."

                existing = fetch_all(
                    conn,
                    "SELECT BookingState FROM user_book WHERE StudentId = ? AND BookId = ? "
                    "AND BorrowState = 0 AND BookingState > 0",
                    (sid, bid),
                )
                if existing:
                    return False, (f"You already have a reservation for this book "
                                   f"(queue number {existing[0]['BookingState']}).")

                queue_len = _count(
                    conn,
                    "SELECT COUNT(*) AS cnt FROM user_book WHERE BookId = ? "
                    "AND BorrowState = 0 AND BookingState > 0",
                    (bid,),
                )
                if queue_len >= active:
                    return False, (f"The reservation queue is full (maximum {active} "
                                   "reservation(s) for this book).")

                max_pos = fetch_all(
                    conn,
                    "SELECT COALESCE(MAX(BookingState), 0) AS m FROM user_book "
                    "WHERE BookId = ? AND BorrowState = 0",
                    (bid,),
                )[0]["m"]
                position = int(max_pos) + 1
                conn.execute(
                    "INSERT INTO user_book (StudentId, BookId, BorrowTime, ReturnTime, BorrowState, BookingState) "
                    "VALUES (?, ?, ?, NULL, 0, ?)",
                    (sid, bid, today, position),
                )
                conn.execute(
                    "UPDATE book SET NumBookinged = ?, UpdateTime = CURRENT_TIMESTAMP WHERE BookId = ?",
                    (queue_len + 1, bid),
                )
        except DatabaseError:
            return False, "Reservation failed because of a database error. No changes were made."

        log_operation("reserve_book", sid, f"book={bid} queue={position}")
        return True, f"Reservation successful for '{book.book_name}'. Your queue number is {position}."

    def cancel_reservation(self, student_id, book_id):
        """Cancel a queued reservation. Returns (bool success, str message)."""
        sid, bid, error = _normalize_ids(student_id, book_id)
        if error:
            return False, error
        try:
            with db_manager.transaction() as conn:
                if not remove_reservation(conn, sid, bid):
                    return False, "No reservation was found for this student ID and book."
                queue_len = _count(
                    conn,
                    "SELECT COUNT(*) AS cnt FROM user_book WHERE BookId = ? "
                    "AND BorrowState = 0 AND BookingState > 0",
                    (bid,),
                )
                conn.execute("UPDATE book SET NumBookinged = ? WHERE BookId = ?", (queue_len, bid))
        except DatabaseError:
            return False, "Cancellation failed because of a database error."
        log_operation("cancel_reservation", sid, f"book={bid}")
        return True, "Your reservation has been cancelled."


borrow_service = BorrowService()
