"""Circulation service: borrowing, returning, reserving and personal history."""
import datetime

from config.settings import (LOAN_PERIOD_DAYS, MAX_BORROW_ADMIN, MAX_BORROW_REGULAR,
                             MAX_COPIES_PER_USER_PER_BOOK)
from models.loan import Loan
from services.auth_service import auth_service
from utils.database import DatabaseError, db_manager
from utils.logger import log_operation
from utils.validators import validator

DB_ERROR_MESSAGE = "A database error occurred. Please try again later."
UNREGISTERED_MESSAGE = ("Authentication failed: this student ID is not registered. "
                        "Please log in or register before borrowing.")


def _clean(value) -> str:
    return "" if value is None else str(value).strip()


def _operator(default: str) -> str:
    user = auth_service.current_user
    return user.student_id if user else default


def _scalar(conn, sql: str, params=()) -> int:
    row = conn.execute(sql, tuple(params)).fetchone()
    return int(row[0]) if row and row[0] is not None else 0


def _find_user(conn, student_id: str) -> dict | None:
    rows = db_manager.fetch_all(conn, "SELECT * FROM user WHERE StudentId = ?", (student_id,))
    return rows[0] if rows else None


def _find_book(conn, book_id: str) -> dict | None:
    rows = db_manager.fetch_all(conn, "SELECT * FROM book WHERE BookId = ?", (book_id,))
    return rows[0] if rows else None


def refresh_inventory(conn, book_id: str) -> int:
    """Recalculate NumCanBorrow and NumBookinged from the circulation records.

    Returns the number of copies currently available for loan.
    """
    total = _scalar(conn, "SELECT NumStorage FROM book WHERE BookId = ?", (book_id,))
    active = _scalar(conn, "SELECT COUNT(*) FROM user_book WHERE BookId = ? AND BorrowState = 1", (book_id,))
    reserved = _scalar(conn, "SELECT COUNT(*) FROM user_book WHERE BookId = ? AND BorrowState = 0 "
                             "AND BookingState > 0", (book_id,))
    available = max(0, total - active)
    conn.execute(
        "UPDATE book SET NumCanBorrow = ?, NumBookinged = ?, UpdateTime = CURRENT_TIMESTAMP WHERE BookId = ?",
        (available, reserved, book_id),
    )
    return available


class BorrowService:
    """Business rules for borrowing, returning and reserving books."""

    def borrow_book(self, student_id, book_id) -> tuple[bool, str]:
        student_id = _clean(student_id)
        book_id = _clean(book_id)
        valid, message = validator.validate_student_id(student_id)
        if not valid:
            return False, message
        valid, message = validator.validate_book_id(book_id)
        if not valid:
            return False, message
        try:
            with db_manager.transaction() as conn:
                user = _find_user(conn, student_id)
                if user is None:
                    return False, UNREGISTERED_MESSAGE
                book = _find_book(conn, book_id)
                if book is None:
                    return False, f"Book '{book_id}' does not exist."
                title = book["BookName"]

                # Duplicate borrowing check (before stock, so the user gets the precise reason).
                same_active = _scalar(conn, "SELECT COUNT(*) FROM user_book WHERE StudentId = ? "
                                            "AND BookId = ? AND BorrowState = 1", (student_id, book_id))
                if same_active >= MAX_COPIES_PER_USER_PER_BOOK:
                    return False, (f"This book is already borrowed by the current user "
                                   f"({same_active} copies, maximum {MAX_COPIES_PER_USER_PER_BOOK} reached).")

                limit = MAX_BORROW_ADMIN if user["IsAdmin"] else MAX_BORROW_REGULAR
                total_active = _scalar(conn, "SELECT COUNT(*) FROM user_book WHERE StudentId = ? "
                                             "AND BorrowState = 1", (student_id,))
                if total_active >= limit:
                    return False, (f"Borrowing limit reached: you can hold at most {limit} books. "
                                   "Please return a book first.")

                # Availability = total stock minus copies currently on loan.
                total_stock = int(book["NumStorage"] or 0)
                on_loan = _scalar(conn, "SELECT COUNT(*) FROM user_book WHERE BookId = ? "
                                        "AND BorrowState = 1", (book_id,))
                if max(0, total_stock - on_loan) <= 0:
                    return False, (f"Insufficient stock: '{title}' has no copies available. "
                                   "You can reserve it instead.")

                today = datetime.date.today()
                conn.execute(
                    "INSERT INTO user_book (StudentId, BookId, BorrowTime, ReturnTime, BorrowState, BookingState) "
                    "VALUES (?, ?, ?, NULL, 1, 0)",
                    (student_id, book_id, today.isoformat()),
                )
                remaining = refresh_inventory(conn, book_id)
        except DatabaseError:
            return False, DB_ERROR_MESSAGE
        due = datetime.date.today() + datetime.timedelta(days=LOAN_PERIOD_DAYS)
        log_operation("borrow", _operator(student_id), f"Borrowed book {book_id} '{title}'")
        return True, (f"Borrowing successful! '{title}' is due on {due.isoformat()}. "
                      f"Copies still available: {remaining}.")

    def return_book(self, student_id, book_id) -> tuple[bool, str]:
        student_id = _clean(student_id)
        book_id = _clean(book_id)
        valid, message = validator.validate_student_id(student_id)
        if not valid:
            return False, message
        valid, message = validator.validate_book_id(book_id)
        if not valid:
            return False, message
        notified = None
        try:
            with db_manager.transaction() as conn:
                loans = db_manager.fetch_all(
                    conn,
                    "SELECT * FROM user_book WHERE StudentId = ? AND BookId = ? AND BorrowState = 1 "
                    "ORDER BY LoanId LIMIT 1",
                    (student_id, book_id),
                )
                if not loans:
                    return False, "No active loan of this book was found for that student ID."
                book = _find_book(conn, book_id)
                title = book["BookName"] if book else book_id
                conn.execute(
                    "UPDATE user_book SET BorrowState = 0, ReturnTime = ?, UpdateTime = CURRENT_TIMESTAMP "
                    "WHERE LoanId = ?",
                    (datetime.date.today().isoformat(), loans[0]["LoanId"]),
                )
                # Reservation queue: notify the first user in line and advance the queue.
                queue = db_manager.fetch_all(
                    conn,
                    "SELECT * FROM user_book WHERE BookId = ? AND BorrowState = 0 AND BookingState > 0 "
                    "ORDER BY BookingState LIMIT 1",
                    (book_id,),
                )
                if queue:
                    first = queue[0]
                    conn.execute("DELETE FROM user_book WHERE LoanId = ?", (first["LoanId"],))
                    conn.execute(
                        "UPDATE user_book SET BookingState = BookingState - 1 "
                        "WHERE BookId = ? AND BorrowState = 0 AND BookingState > ?",
                        (book_id, first["BookingState"]),
                    )
                    notified = first["StudentId"]
                remaining = refresh_inventory(conn, book_id)
        except DatabaseError:
            return False, DB_ERROR_MESSAGE
        log_operation("return", _operator(student_id), f"Returned book {book_id} '{title}'")
        message = f"Return successful! '{title}' has been returned. Copies available: {remaining}."
        if notified:
            log_operation("reservation_notify", notified, f"Notified: book {book_id} is available")
            message += f" The next reserved user ({notified}) has been notified."
        return True, message

    def reserve_book(self, student_id, book_id) -> tuple[bool, str]:
        student_id = _clean(student_id)
        book_id = _clean(book_id)
        valid, message = validator.validate_student_id(student_id)
        if not valid:
            return False, message
        valid, message = validator.validate_book_id(book_id)
        if not valid:
            return False, message
        try:
            with db_manager.transaction() as conn:
                if _find_user(conn, student_id) is None:
                    return False, "Student ID not found. Please register before reserving."
                book = _find_book(conn, book_id)
                if book is None:
                    return False, f"Book '{book_id}' does not exist."
                total_stock = int(book["NumStorage"] or 0)
                on_loan = _scalar(conn, "SELECT COUNT(*) FROM user_book WHERE BookId = ? "
                                        "AND BorrowState = 1", (book_id,))
                if max(0, total_stock - on_loan) > 0:
                    return False, "Copies are currently available. Please borrow the book directly."
                existing = db_manager.fetch_all(
                    conn,
                    "SELECT BookingState FROM user_book WHERE StudentId = ? AND BookId = ? "
                    "AND BorrowState = 0 AND BookingState > 0",
                    (student_id, book_id),
                )
                if existing:
                    return False, (f"You are already in the reservation queue for this book "
                                   f"(position {existing[0]['BookingState']}).")
                queued = _scalar(conn, "SELECT COUNT(*) FROM user_book WHERE BookId = ? AND BorrowState = 0 "
                                       "AND BookingState > 0", (book_id,))
                if queued >= total_stock:
                    return False, f"The reservation queue is full (maximum {total_stock} reservations)."
                position = queued + 1
                conn.execute(
                    "INSERT INTO user_book (StudentId, BookId, BorrowTime, ReturnTime, BorrowState, BookingState) "
                    "VALUES (?, ?, ?, NULL, 0, ?)",
                    (student_id, book_id, datetime.date.today().isoformat(), position),
                )
                refresh_inventory(conn, book_id)
                title = book["BookName"]
        except DatabaseError:
            return False, DB_ERROR_MESSAGE
        log_operation("reserve", _operator(student_id), f"Reserved book {book_id} '{title}' at queue {position}")
        return True, f"Reservation successful for '{title}'! Your queue number is {position}."

    def get_user_circulation(self, student_id) -> dict:
        """Return the user's borrowed, reserved and returned records, each as a list of Loan."""
        result = {"borrowed": [], "reservations": [], "history": []}
        try:
            rows = db_manager.execute_query(
                "SELECT u.*, b.BookName AS BookName FROM user_book u "
                "LEFT JOIN book b ON u.BookId = b.BookId "
                "WHERE u.StudentId = ? ORDER BY u.LoanId DESC",
                (_clean(student_id),),
            )
        except DatabaseError:
            return result
        for row in rows:
            loan = Loan.from_row(row)
            if loan.borrow_state:
                result["borrowed"].append(loan)
            elif loan.is_reservation:
                result["reservations"].append(loan)
            else:
                result["history"].append(loan)
        return result

    def list_active_loans(self) -> list[Loan]:
        try:
            rows = db_manager.execute_query(
                "SELECT u.*, b.BookName AS BookName FROM user_book u "
                "LEFT JOIN book b ON u.BookId = b.BookId WHERE u.BorrowState = 1 "
                "ORDER BY u.BorrowTime, u.LoanId")
        except DatabaseError:
            return []
        return [Loan.from_row(row) for row in rows]

    def list_reservations(self) -> list[Loan]:
        try:
            rows = db_manager.execute_query(
                "SELECT u.*, b.BookName AS BookName FROM user_book u "
                "LEFT JOIN book b ON u.BookId = b.BookId WHERE u.BorrowState = 0 AND u.BookingState > 0 "
                "ORDER BY u.BookId, u.BookingState")
        except DatabaseError:
            return []
        return [Loan.from_row(row) for row in rows]


borrow_service = BorrowService()
