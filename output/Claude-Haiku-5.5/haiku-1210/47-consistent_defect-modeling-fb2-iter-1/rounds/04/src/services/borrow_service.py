"""Circulation service: borrowing, returning, reservations and circulation queries."""
import datetime

from config.settings import (
    LOAN_PERIOD_DAYS,
    MAX_BORROW_ADMIN,
    MAX_BORROW_REGULAR,
    MAX_COPIES_PER_USER_PER_BOOK,
)
from models.book import Book
from services.auth_service import current_actor_id
from utils.database import db_manager, db_safe, fetch_one
from utils.logger import log_operation, log_system_event
from utils.validators import clean_text, validator


def _today():
    return datetime.date.today().isoformat()


def _due_date(start_text):
    return (datetime.date.fromisoformat(start_text) + datetime.timedelta(days=LOAN_PERIOD_DAYS)).isoformat()


def _scalar(conn, sql, params=()):
    row = conn.execute(sql, tuple(params)).fetchone()
    return int(row[0]) if row is not None and row[0] is not None else 0


class BorrowService:
    @db_safe((False, "Borrowing failed because of a database error."))
    def borrow_book(self, student_id, book_id):
        student_id = clean_text(student_id)
        book_id = clean_text(book_id)
        valid, error = validator.validate_student_id(student_id)
        if not valid:
            return False, error
        valid, error = validator.validate_book_id(book_id)
        if not valid:
            return False, error
        today = _today()
        with db_manager.transaction() as conn:
            user_row = fetch_one(conn, "SELECT StudentId, Name, IsAdmin FROM user WHERE StudentId = ?",
                                 (student_id,))
            if user_row is None:
                return False, ("Authentication failed: student ID not found. "
                               "Please register or log in first.")
            book_row = fetch_one(conn, "SELECT * FROM book WHERE BookId = ?", (book_id,))
            if book_row is None:
                return False, f"Book ID '{book_id}' does not exist."
            book = Book.from_row(book_row)
            same = _scalar(conn,
                           "SELECT COUNT(*) FROM user_book WHERE StudentId = ? AND BookId = ? "
                           "AND BorrowState = 1 AND BookingState = 0", (student_id, book_id))
            if same >= MAX_COPIES_PER_USER_PER_BOOK:
                return False, (f"Duplicate borrow blocked: '{book.book_name}' is already borrowed by the "
                               f"current user ({same} copies already borrowed; the limit is "
                               f"{MAX_COPIES_PER_USER_PER_BOOK} copies per book).")
            if same >= 1 and book.num_can_borrow <= 0:
                return False, (f"Duplicate borrow blocked: '{book.book_name}' is already borrowed by the "
                               f"current user ({same} copy already borrowed). No further copies are available.")
            if book.num_can_borrow <= 0:
                return False, (f"Insufficient stock: '{book.book_name}' has no available copies. "
                               f"You may reserve it instead.")
            is_admin = int(user_row["IsAdmin"] or 0) == 1
            limit = MAX_BORROW_ADMIN if is_admin else MAX_BORROW_REGULAR
            active = _scalar(conn,
                             "SELECT COUNT(*) FROM user_book WHERE StudentId = ? "
                             "AND BorrowState = 1 AND BookingState = 0", (student_id,))
            if active >= limit:
                role = "administrators" if is_admin else "regular users"
                return False, f"Borrowing limit reached: {role} may hold up to {limit} books. Return a book first."
            reservation = fetch_one(conn,
                                    "SELECT RecordId, BookingState FROM user_book WHERE StudentId = ? "
                                    "AND BookId = ? AND BorrowState = 0 AND BookingState > 0 "
                                    "ORDER BY RecordId LIMIT 1", (student_id, book_id))
            if reservation is not None:
                conn.execute(
                    "UPDATE user_book SET BorrowState = 1, BorrowTime = ?, ReturnTime = NULL, "
                    "BookingState = 0, UpdateTime = CURRENT_TIMESTAMP WHERE RecordId = ?",
                    (today, reservation["RecordId"]),
                )
                conn.execute(
                    "UPDATE user_book SET BookingState = BookingState - 1 "
                    "WHERE BookId = ? AND BorrowState = 0 AND BookingState > ?",
                    (book_id, reservation["BookingState"]),
                )
                conn.execute("UPDATE book SET NumBookinged = NumBookinged - 1 WHERE BookId = ?", (book_id,))
            else:
                conn.execute(
                    "INSERT INTO user_book (StudentId, BookId, BorrowTime, ReturnTime, BorrowState, BookingState) "
                    "VALUES (?, ?, ?, NULL, 1, 0)",
                    (student_id, book_id, today),
                )
            conn.execute(
                "UPDATE book SET NumCanBorrow = NumCanBorrow - 1, UpdateTime = CURRENT_TIMESTAMP "
                "WHERE BookId = ?", (book_id,))
        log_operation("borrow_book", student_id, f"borrowed book {book_id}")
        return True, (f"Borrow successful! '{book.book_name}' (ID: {book_id}). "
                      f"Borrow date: {today}, due date: {_due_date(today)}.")

    @db_safe((False, "Return failed because of a database error."))
    def return_book(self, student_id, book_id):
        student_id = clean_text(student_id)
        book_id = clean_text(book_id)
        today = _today()
        with db_manager.transaction() as conn:
            loan = fetch_one(conn,
                             "SELECT RecordId, BorrowTime FROM user_book WHERE StudentId = ? AND BookId = ? "
                             "AND BorrowState = 1 AND BookingState = 0 ORDER BY RecordId LIMIT 1",
                             (student_id, book_id))
            if loan is None:
                return False, "No active loan of this book was found for this student ID."
            book_row = fetch_one(conn, "SELECT BookName FROM book WHERE BookId = ?", (book_id,))
            title = book_row["BookName"] if book_row else book_id
            conn.execute(
                "UPDATE user_book SET BorrowState = 0, ReturnTime = ?, UpdateTime = CURRENT_TIMESTAMP "
                "WHERE RecordId = ?", (today, loan["RecordId"]))
            conn.execute(
                "UPDATE book SET NumCanBorrow = MIN(NumStorage, NumCanBorrow + 1), "
                "UpdateTime = CURRENT_TIMESTAMP WHERE BookId = ?", (book_id,))
            head = fetch_one(conn,
                             "SELECT StudentId FROM user_book WHERE BookId = ? AND BorrowState = 0 "
                             "AND BookingState > 0 ORDER BY BookingState LIMIT 1", (book_id,))
        days = (datetime.date.fromisoformat(today) - datetime.date.fromisoformat(loan["BorrowTime"])).days
        message = f"Return successful! '{title}' (ID: {book_id}) returned on {today}."
        if days > LOAN_PERIOD_DAYS:
            message += f" Note: this loan was overdue ({days} days)."
        if head is not None:
            message += f" Reservation queue: student {head['StudentId']} is first in line and has been notified."
            log_system_event("reservation_notice", f"book {book_id} available for {head['StudentId']}")
        log_operation("return_book", student_id, f"returned book {book_id}")
        return True, message

    @db_safe((False, "Reservation failed because of a database error."))
    def reserve_book(self, student_id, book_id):
        student_id = clean_text(student_id)
        book_id = clean_text(book_id)
        valid, error = validator.validate_student_id(student_id)
        if not valid:
            return False, error
        valid, error = validator.validate_book_id(book_id)
        if not valid:
            return False, error
        today = _today()
        with db_manager.transaction() as conn:
            if fetch_one(conn, "SELECT StudentId FROM user WHERE StudentId = ?", (student_id,)) is None:
                return False, "Student ID not found. Please register first."
            book_row = fetch_one(conn, "SELECT * FROM book WHERE BookId = ?", (book_id,))
            if book_row is None:
                return False, f"Book ID '{book_id}' does not exist."
            book = Book.from_row(book_row)
            if book.num_can_borrow > 0:
                return False, (f"'{book.book_name}' is currently available. "
                               f"Please borrow it directly instead of reserving.")
            existing = fetch_one(conn,
                                 "SELECT BookingState FROM user_book WHERE StudentId = ? AND BookId = ? "
                                 "AND BorrowState = 0 AND BookingState > 0", (student_id, book_id))
            if existing is not None:
                return False, (f"You are already in the reservation queue for '{book.book_name}' "
                               f"(queue number {existing['BookingState']}).")
            if book.num_bookinged >= book.num_storage:
                return False, "The reservation queue is full (reservations cannot exceed the stock quantity)."
            position = book.num_bookinged + 1
            conn.execute(
                "INSERT INTO user_book (StudentId, BookId, BorrowTime, ReturnTime, BorrowState, BookingState) "
                "VALUES (?, ?, ?, NULL, 0, ?)", (student_id, book_id, today, position))
            conn.execute(
                "UPDATE book SET NumBookinged = NumBookinged + 1, UpdateTime = CURRENT_TIMESTAMP "
                "WHERE BookId = ?", (book_id,))
        log_operation("reserve_book", student_id, f"reserved book {book_id} queue={position}")
        return True, f"Reservation successful! You are number {position} in the queue for '{book.book_name}'."

    @db_safe((False, "Cancellation failed because of a database error."))
    def cancel_reservation(self, student_id, book_id):
        student_id = clean_text(student_id)
        book_id = clean_text(book_id)
        with db_manager.transaction() as conn:
            existing = fetch_one(conn,
                                 "SELECT RecordId, BookingState FROM user_book WHERE StudentId = ? "
                                 "AND BookId = ? AND BorrowState = 0 AND BookingState > 0",
                                 (student_id, book_id))
            if existing is None:
                return False, "No reservation was found for this book."
            conn.execute("DELETE FROM user_book WHERE RecordId = ?", (existing["RecordId"],))
            conn.execute(
                "UPDATE user_book SET BookingState = BookingState - 1 "
                "WHERE BookId = ? AND BorrowState = 0 AND BookingState > ?",
                (book_id, existing["BookingState"]))
            conn.execute(
                "UPDATE book SET NumBookinged = NumBookinged - 1, UpdateTime = CURRENT_TIMESTAMP "
                "WHERE BookId = ?", (book_id,))
        log_operation("cancel_reservation", student_id, f"cancelled reservation for {book_id}")
        return True, "Reservation cancelled successfully."

    @db_safe(None)
    def get_user_history(self, student_id):
        """Return a dict with 'borrowing', 'returned' and 'reservations' lists for a student."""
        student_id = clean_text(student_id)
        borrowing = db_manager.execute_query(
            "SELECT ub.*, b.BookName FROM user_book ub JOIN book b ON b.BookId = ub.BookId "
            "WHERE ub.StudentId = ? AND ub.BorrowState = 1 AND ub.BookingState = 0 ORDER BY ub.BorrowTime",
            (student_id,))
        returned = db_manager.execute_query(
            "SELECT ub.*, b.BookName FROM user_book ub JOIN book b ON b.BookId = ub.BookId "
            "WHERE ub.StudentId = ? AND ub.BorrowState = 0 AND ub.BookingState = 0 "
            "AND ub.ReturnTime IS NOT NULL ORDER BY ub.ReturnTime DESC", (student_id,))
        reservations = db_manager.execute_query(
            "SELECT ub.*, b.BookName FROM user_book ub JOIN book b ON b.BookId = ub.BookId "
            "WHERE ub.StudentId = ? AND ub.BorrowState = 0 AND ub.BookingState > 0 "
            "ORDER BY ub.BookingState", (student_id,))
        return {"borrowing": borrowing, "returned": returned, "reservations": reservations}

    @db_safe(None)
    def get_active_loans(self):
        return db_manager.execute_query(
            "SELECT ub.*, b.BookName, u.Name FROM user_book ub "
            "JOIN book b ON b.BookId = ub.BookId JOIN user u ON u.StudentId = ub.StudentId "
            "WHERE ub.BorrowState = 1 AND ub.BookingState = 0 ORDER BY ub.BorrowTime, ub.StudentId")

    @db_safe(None)
    def get_overdue_loans(self):
        return db_manager.execute_query(
            "SELECT ub.*, b.BookName, u.Name FROM user_book ub "
            "JOIN book b ON b.BookId = ub.BookId JOIN user u ON u.StudentId = ub.StudentId "
            "WHERE ub.BorrowState = 1 AND ub.BookingState = 0 AND ub.BorrowTime < date('now', ?) "
            "ORDER BY ub.BorrowTime", (f"-{LOAN_PERIOD_DAYS} days",))

    @db_safe(None)
    def get_reservations(self):
        return db_manager.execute_query(
            "SELECT ub.*, b.BookName, u.Name FROM user_book ub "
            "JOIN book b ON b.BookId = ub.BookId JOIN user u ON u.StudentId = ub.StudentId "
            "WHERE ub.BorrowState = 0 AND ub.BookingState > 0 ORDER BY b.BookName, ub.BookingState")


borrow_service = BorrowService()
