"""Circulation service: borrowing, returning, reserving and circulation queries."""
from datetime import date, timedelta

from config.settings import LOAN_PERIOD_DAYS, MAX_BORROW_ADMIN, MAX_BORROW_REGULAR
from models.entities import Loan, Reservation
from services.auth_service import auth_service
from services.book_service import book_service
from utils.database import DatabaseError, db_manager
from utils.logger import log_operation, log_system_event
from utils.validators import validator

DB_ERROR_MSG = "A database error occurred. Please try again later."


def _today():
    return date.today().isoformat()


class BorrowService:
    """Circulation business rules. Operates on the logged-in user's own account."""

    @staticmethod
    def _check_identity(student_id):
        user = auth_service.current_user
        if user is None:
            return False, "Authentication required: please log in before using circulation functions."
        if student_id != user.student_id:
            return False, "Access denied: you can only perform circulation operations on your own account."
        return True, ""

    def borrow_book(self, student_id, book_id):
        """Borrow a book. Returns (success, message)."""
        ok, msg = self._check_identity(student_id)
        if not ok:
            return False, msg
        ok, msg = validator.validate_book_id(book_id)
        if not ok:
            return False, msg
        try:
            with db_manager.transaction() as tx:
                user_rows = tx.query("SELECT IsAdmin FROM user WHERE StudentId = ?", (student_id,))
                if not user_rows:
                    return False, "User account not found."
                is_admin = int(user_rows[0]["IsAdmin"] or 0)

                book_rows = tx.query("SELECT BookName, NumCanBorrow FROM book WHERE BookId = ?", (book_id,))
                if not book_rows:
                    return False, "Book not found. Please check the book ID."
                book = book_rows[0]
                if int(book["NumCanBorrow"] or 0) <= 0:
                    return False, (f"Insufficient stock: '{book['BookName']}' has no copies available. "
                                   "You may reserve it instead.")

                existing = tx.query(
                    "SELECT BorrowState, BookingState FROM user_book WHERE StudentId = ? AND BookId = ?",
                    (student_id, book_id),
                )
                if existing and int(existing[0]["BorrowState"] or 0) == 1:
                    return False, "You have already borrowed this book."

                limit = MAX_BORROW_ADMIN if is_admin else MAX_BORROW_REGULAR
                active = tx.query(
                    "SELECT COUNT(*) AS c FROM user_book WHERE StudentId = ? AND BorrowState = 1", (student_id,)
                )[0]["c"]
                if active >= limit:
                    return False, f"Borrowing limit reached: you may hold at most {limit} books at a time."

                today = _today()
                tx.update(
                    "UPDATE book SET NumCanBorrow = NumCanBorrow - 1, UpdateTime = CURRENT_TIMESTAMP "
                    "WHERE BookId = ? AND NumCanBorrow > 0",
                    (book_id,),
                )
                if existing:
                    if int(existing[0]["BookingState"] or 0) > 0:
                        tx.update(
                            "UPDATE book SET NumBookinged = MAX(NumBookinged - 1, 0) WHERE BookId = ?", (book_id,)
                        )
                    tx.update(
                        "UPDATE user_book SET BorrowTime = ?, ReturnTime = NULL, BorrowState = 1, "
                        "BookingState = 0, UpdateTime = CURRENT_TIMESTAMP WHERE StudentId = ? AND BookId = ?",
                        (today, student_id, book_id),
                    )
                else:
                    tx.update(
                        "INSERT INTO user_book (StudentId, BookId, BorrowTime, ReturnTime, BorrowState, BookingState) "
                        "VALUES (?, ?, ?, NULL, 1, 0)",
                        (student_id, book_id, today),
                    )
                due = (date.today() + timedelta(days=LOAN_PERIOD_DAYS)).isoformat()
                message = f"Borrow successful: '{book['BookName']}' borrowed on {today}. Due date: {due}."
        except DatabaseError:
            return False, DB_ERROR_MSG
        log_operation("BORROW", student_id, f"Borrowed book {book_id}")
        return True, message

    def return_book(self, student_id, book_id):
        """Return a borrowed book and notify the next reservation in the queue."""
        ok, msg = self._check_identity(student_id)
        if not ok:
            return False, msg
        ok, msg = validator.validate_book_id(book_id)
        if not ok:
            return False, msg
        try:
            with db_manager.transaction() as tx:
                rows = tx.query(
                    "SELECT BorrowState FROM user_book WHERE StudentId = ? AND BookId = ?", (student_id, book_id)
                )
                if not rows or int(rows[0]["BorrowState"] or 0) != 1:
                    return False, "Return failed: you have not borrowed this book."
                today = _today()
                tx.update(
                    "UPDATE user_book SET BorrowState = 0, ReturnTime = ?, BookingState = 0, "
                    "UpdateTime = CURRENT_TIMESTAMP WHERE StudentId = ? AND BookId = ?",
                    (today, student_id, book_id),
                )
                tx.update(
                    "UPDATE book SET NumCanBorrow = MIN(NumCanBorrow + 1, NumStorage), "
                    "UpdateTime = CURRENT_TIMESTAMP WHERE BookId = ?",
                    (book_id,),
                )
                title_rows = tx.query("SELECT BookName FROM book WHERE BookId = ?", (book_id,))
                title = title_rows[0]["BookName"] if title_rows else book_id
                message = f"Return successful: '{title}' returned on {today}."

                queue = tx.query(
                    "SELECT StudentId FROM user_book WHERE BookId = ? AND BookingState > 0 "
                    "ORDER BY BookingState ASC LIMIT 1",
                    (book_id,),
                )
                if queue:
                    notified = queue[0]["StudentId"]
                    tx.update(
                        "UPDATE user_book SET BookingState = 0, UpdateTime = CURRENT_TIMESTAMP "
                        "WHERE StudentId = ? AND BookId = ?",
                        (notified, book_id),
                    )
                    tx.update(
                        "UPDATE book SET NumBookinged = MAX(NumBookinged - 1, 0) WHERE BookId = ?", (book_id,)
                    )
                    message += f" The next user in the reservation queue ({notified}) has been notified."
                    log_system_event("RESERVATION_NOTICE", f"Book {book_id} is available for {notified}")
        except DatabaseError:
            return False, DB_ERROR_MSG
        log_operation("RETURN", student_id, f"Returned book {book_id}")
        return True, message

    def reserve_book(self, student_id, book_id):
        """Join the reservation queue for a book that is out of stock. Returns (success, message)."""
        ok, msg = self._check_identity(student_id)
        if not ok:
            return False, msg
        ok, msg = validator.validate_book_id(book_id)
        if not ok:
            return False, msg
        try:
            with db_manager.transaction() as tx:
                if not tx.query("SELECT 1 AS x FROM user WHERE StudentId = ?", (student_id,)):
                    return False, "User account not found."
                book_rows = tx.query(
                    "SELECT BookName, NumStorage, NumCanBorrow, NumBookinged FROM book WHERE BookId = ?", (book_id,)
                )
                if not book_rows:
                    return False, "Book not found. Please check the book ID."
                book = book_rows[0]
                if int(book["NumCanBorrow"] or 0) > 0:
                    return False, "This book is currently available. Please borrow it directly instead of reserving."
                existing = tx.query(
                    "SELECT BorrowState, BookingState FROM user_book WHERE StudentId = ? AND BookId = ?",
                    (student_id, book_id),
                )
                if existing and int(existing[0]["BorrowState"] or 0) == 1:
                    return False, "You have already borrowed this book."
                if existing and int(existing[0]["BookingState"] or 0) > 0:
                    return False, f"You are already in the reservation queue (position {existing[0]['BookingState']})."
                if int(book["NumBookinged"] or 0) >= int(book["NumStorage"] or 0):
                    return False, "The reservation queue is full for this book."
                position = tx.query(
                    "SELECT COALESCE(MAX(BookingState), 0) + 1 AS pos FROM user_book WHERE BookId = ?", (book_id,)
                )[0]["pos"]
                if existing:
                    tx.update(
                        "UPDATE user_book SET BookingState = ?, UpdateTime = CURRENT_TIMESTAMP "
                        "WHERE StudentId = ? AND BookId = ?",
                        (position, student_id, book_id),
                    )
                else:
                    tx.update(
                        "INSERT INTO user_book (StudentId, BookId, BorrowTime, ReturnTime, BorrowState, BookingState) "
                        "VALUES (?, ?, ?, NULL, 0, ?)",
                        (student_id, book_id, _today(), position),
                    )
                tx.update(
                    "UPDATE book SET NumBookinged = NumBookinged + 1, UpdateTime = CURRENT_TIMESTAMP WHERE BookId = ?",
                    (book_id,),
                )
                message = f"Reservation successful for '{book['BookName']}'. Your queue number is {position}."
        except DatabaseError:
            return False, DB_ERROR_MSG
        log_operation("RESERVE", student_id, f"Reserved book {book_id} at queue {position}")
        return True, message

    def cancel_reservation(self, student_id, book_id):
        """Leave the reservation queue. Returns (success, message)."""
        ok, msg = self._check_identity(student_id)
        if not ok:
            return False, msg
        try:
            with db_manager.transaction() as tx:
                rows = tx.query(
                    "SELECT BookingState, ReturnTime FROM user_book WHERE StudentId = ? AND BookId = ?",
                    (student_id, book_id),
                )
                if not rows or int(rows[0]["BookingState"] or 0) == 0:
                    return False, "You do not have a reservation for this book."
                if rows[0]["ReturnTime"] is None:
                    tx.update("DELETE FROM user_book WHERE StudentId = ? AND BookId = ?", (student_id, book_id))
                else:
                    tx.update(
                        "UPDATE user_book SET BookingState = 0, UpdateTime = CURRENT_TIMESTAMP "
                        "WHERE StudentId = ? AND BookId = ?",
                        (student_id, book_id),
                    )
                tx.update("UPDATE book SET NumBookinged = MAX(NumBookinged - 1, 0) WHERE BookId = ?", (book_id,))
        except DatabaseError:
            return False, DB_ERROR_MSG
        log_operation("CANCEL_RESERVATION", student_id, f"Cancelled reservation for {book_id}")
        return True, "Your reservation has been cancelled."

    def get_user_circulation(self, student_id):
        """Return {'borrowing', 'reservations', 'ready', 'history'} lists of Loan objects, or None on error."""
        try:
            rows = db_manager.execute_query(
                "SELECT ub.*, b.BookName FROM user_book ub JOIN book b ON b.BookId = ub.BookId "
                "WHERE ub.StudentId = ? ORDER BY ub.BorrowTime DESC",
                (student_id,),
            )
        except DatabaseError:
            return None
        loans = [Loan.from_row(r) for r in rows]
        return {
            "borrowing": [l for l in loans if l.borrow_state],
            "reservations": [l for l in loans if not l.borrow_state and l.booking_state > 0],
            "ready": [l for l in loans if not l.borrow_state and l.booking_state == 0 and not l.return_time],
            "history": [l for l in loans if not l.borrow_state and l.booking_state == 0 and l.return_time],
        }

    def get_active_loans(self):
        """All currently borrowed items (administrator view)."""
        try:
            rows = db_manager.execute_query(
                "SELECT ub.*, b.BookName, u.Name FROM user_book ub "
                "JOIN book b ON b.BookId = ub.BookId JOIN user u ON u.StudentId = ub.StudentId "
                "WHERE ub.BorrowState = 1 ORDER BY ub.BorrowTime ASC"
            )
        except DatabaseError:
            return []
        return [Loan.from_row(r) for r in rows]

    def get_reservation_queues(self):
        """All reservation queue entries ordered by book and queue position."""
        try:
            rows = db_manager.execute_query(
                "SELECT ub.*, b.BookName, u.Name FROM user_book ub "
                "JOIN book b ON b.BookId = ub.BookId JOIN user u ON u.StudentId = ub.StudentId "
                "WHERE ub.BookingState > 0 ORDER BY ub.BookId, ub.BookingState"
            )
        except DatabaseError:
            return []
        return [Reservation.from_loan(Loan.from_row(r)) for r in rows]

    def get_book_status(self, book_id):
        """Return {'book', 'borrowing', 'reservations'} for a book, or None if it does not exist."""
        book = book_service.get_book_by_id(book_id)
        if book is None:
            return None
        try:
            rows = db_manager.execute_query(
                "SELECT ub.*, u.Name FROM user_book ub JOIN user u ON u.StudentId = ub.StudentId "
                "WHERE ub.BookId = ? ORDER BY ub.BorrowTime",
                (book_id,),
            )
        except DatabaseError:
            rows = []
        loans = [Loan.from_row(r) for r in rows]
        return {
            "book": book,
            "borrowing": [l for l in loans if l.borrow_state],
            "reservations": [Reservation.from_loan(l) for l in loans if l.booking_state > 0],
        }


borrow_service = BorrowService()
