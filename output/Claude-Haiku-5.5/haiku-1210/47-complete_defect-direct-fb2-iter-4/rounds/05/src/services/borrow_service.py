"""Circulation services: borrowing, returning, reservation queues and circulation queries."""
from datetime import date, timedelta

from config.settings import LOAN_PERIOD_DAYS, MAX_BORROW_LIMIT, MAX_RESERVATIONS_PER_BOOK
from services.auth_service import auth_service
from utils.database import BusinessRuleError, DatabaseError, db_manager
from utils.logger import log_operation
from utils.validators import validator

DB_ERROR_MSG = "A database error occurred. Please try again later."


def compute_due_date(borrow_time):
    """Due date (YYYY-MM-DD) for a loan that started on borrow_time."""
    return (date.fromisoformat(str(borrow_time)) + timedelta(days=LOAN_PERIOD_DAYS)).isoformat()


def is_overdue(borrow_time):
    """True when today is past the due date of a loan that started on borrow_time."""
    return date.today() > date.fromisoformat(str(borrow_time)) + timedelta(days=LOAN_PERIOD_DAYS)


def annotate_loans(rows):
    """Add DueDate and Status ('ON LOAN' or 'OVERDUE') to loan rows in place."""
    for row in rows:
        row["DueDate"] = compute_due_date(row["BorrowTime"])
        row["Status"] = "OVERDUE" if is_overdue(row["BorrowTime"]) else "ON LOAN"
    return rows


class BorrowService:
    @staticmethod
    def _check_ids(student_id, book_id):
        ok, message = validator.validate_student_id(student_id)
        if not ok:
            return message
        ok, message = validator.validate_book_id(book_id)
        if not ok:
            return message
        return None

    def borrow_book(self, student_id, book_id):
        student_id = (student_id or "").strip()
        book_id = (book_id or "").strip()
        # Authentication: the borrower must be logged in as the same student
        if not auth_service.is_logged_in() or auth_service.current_user["StudentId"] != student_id:
            return False, "Authentication required: please log in with this student ID before borrowing."
        error = self._check_ids(student_id, book_id)
        if error:
            return False, error
        today = date.today()
        try:
            with db_manager.transaction() as conn:
                if conn.execute("SELECT 1 FROM user WHERE StudentId = ?", (student_id,)).fetchone() is None:
                    raise BusinessRuleError("User account not found.")
                book = conn.execute("SELECT * FROM book WHERE BookId = ?", (book_id,)).fetchone()
                if book is None:
                    raise BusinessRuleError("Book not found. Please check the book ID.")
                active = conn.execute(
                    "SELECT COUNT(*) AS c FROM user_book WHERE StudentId = ? AND BorrowState = 1", (student_id,)
                ).fetchone()["c"]
                if active >= MAX_BORROW_LIMIT:
                    raise BusinessRuleError(
                        f"Borrowing limit reached ({MAX_BORROW_LIMIT} books). Please return a book before borrowing another."
                    )
                if conn.execute(
                    "SELECT 1 FROM user_book WHERE StudentId = ? AND BookId = ? AND BorrowState = 1",
                    (student_id, book_id),
                ).fetchone():
                    raise BusinessRuleError("You already have a copy of this book on loan.")
                available = book["NumCanBorrow"]
                if available <= 0:
                    raise BusinessRuleError(
                        "Insufficient stock: this book is currently out of stock. You may reserve it to join the queue."
                    )
                reservation = conn.execute(
                    "SELECT Id, BookingState FROM user_book WHERE StudentId = ? AND BookId = ? AND BookingState > 0",
                    (student_id, book_id),
                ).fetchone()
                if reservation is not None:
                    position = reservation["BookingState"]
                    if position > available:
                        raise BusinessRuleError(
                            f"Your reservation is queue number {position}, but only {available} copy/copies "
                            "are available. Please wait for your turn."
                        )
                    # Consume the reservation: remove it and move the rest of the queue up
                    conn.execute("DELETE FROM user_book WHERE Id = ?", (reservation["Id"],))
                    conn.execute(
                        "UPDATE user_book SET BookingState = BookingState - 1 WHERE BookId = ? AND BookingState > ?",
                        (book_id, position),
                    )
                    conn.execute("UPDATE book SET NumBookinged = NumBookinged - 1 WHERE BookId = ?", (book_id,))
                else:
                    free = available - book["NumBookinged"]
                    if free <= 0:
                        raise BusinessRuleError(
                            "All available copies are reserved by other readers in the queue. "
                            "You may reserve this book instead."
                        )
                conn.execute(
                    "UPDATE book SET NumStorage = NumStorage - 1, NumCanBorrow = NumCanBorrow - 1, "
                    "UpdateTime = CURRENT_TIMESTAMP WHERE BookId = ? AND NumCanBorrow > 0",
                    (book_id,),
                )
                conn.execute(
                    "INSERT INTO user_book (StudentId, BookId, BorrowTime, ReturnTime, BorrowState, BookingState) "
                    "VALUES (?, ?, ?, NULL, 1, 0)",
                    (student_id, book_id, today.isoformat()),
                )
                book_name = book["BookName"]
                remaining = available - 1
        except BusinessRuleError as exc:
            return False, str(exc)
        except DatabaseError:
            return False, DB_ERROR_MSG
        log_operation("BORROW", student_id, f"book={book_id}")
        due = (today + timedelta(days=LOAN_PERIOD_DAYS)).isoformat()
        return True, (f"Borrow successful: '{book_name}' (ID {book_id}). Due date: {due}. "
                      f"Remaining stock: {remaining}.")

    def return_book(self, student_id, book_id):
        student_id = (student_id or "").strip()
        book_id = (book_id or "").strip()
        error = self._check_ids(student_id, book_id)
        if error:
            return False, error
        today = date.today().isoformat()
        try:
            with db_manager.transaction() as conn:
                loan = conn.execute(
                    "SELECT Id, BorrowTime FROM user_book WHERE StudentId = ? AND BookId = ? AND BorrowState = 1 "
                    "ORDER BY Id LIMIT 1",
                    (student_id, book_id),
                ).fetchone()
                if loan is None:
                    raise BusinessRuleError("No active loan of this book was found for your account.")
                conn.execute(
                    "UPDATE user_book SET BorrowState = 0, ReturnTime = ?, UpdateTime = CURRENT_TIMESTAMP WHERE Id = ?",
                    (today, loan["Id"]),
                )
                conn.execute(
                    "UPDATE book SET NumStorage = NumStorage + 1, NumCanBorrow = NumCanBorrow + 1, "
                    "UpdateTime = CURRENT_TIMESTAMP WHERE BookId = ?",
                    (book_id,),
                )
                book = conn.execute("SELECT BookName FROM book WHERE BookId = ?", (book_id,)).fetchone()
                next_reader = conn.execute(
                    "SELECT StudentId FROM user_book WHERE BookId = ? AND BookingState > 0 "
                    "ORDER BY BookingState LIMIT 1",
                    (book_id,),
                ).fetchone()
                book_name = book["BookName"]
                overdue = is_overdue(loan["BorrowTime"])
        except BusinessRuleError as exc:
            return False, str(exc)
        except DatabaseError:
            return False, DB_ERROR_MSG
        log_operation("RETURN", student_id, f"book={book_id}")
        message = f"Return successful: '{book_name}' returned on {today}."
        if overdue:
            message += " Note: the book was returned after the loan period (overdue)."
        if next_reader is not None:
            message += (f" Reservation notice: reader {next_reader['StudentId']} is first in the queue "
                        "and has been notified.")
            log_operation("RESERVATION_NOTICE", next_reader["StudentId"], f"book={book_id} available")
        return True, message

    def reserve_book(self, student_id, book_id):
        student_id = (student_id or "").strip()
        book_id = (book_id or "").strip()
        error = self._check_ids(student_id, book_id)
        if error:
            return False, error
        today = date.today().isoformat()
        try:
            with db_manager.transaction() as conn:
                if conn.execute("SELECT 1 FROM user WHERE StudentId = ?", (student_id,)).fetchone() is None:
                    raise BusinessRuleError("User account not found.")
                book = conn.execute("SELECT * FROM book WHERE BookId = ?", (book_id,)).fetchone()
                if book is None:
                    raise BusinessRuleError("Book not found. Please check the book ID.")
                if conn.execute(
                    "SELECT 1 FROM user_book WHERE StudentId = ? AND BookId = ? AND BorrowState = 1",
                    (student_id, book_id),
                ).fetchone():
                    raise BusinessRuleError("You currently have this book on loan. Return it before reserving again.")
                existing = conn.execute(
                    "SELECT BookingState FROM user_book WHERE StudentId = ? AND BookId = ? AND BookingState > 0",
                    (student_id, book_id),
                ).fetchone()
                if existing is not None:
                    raise BusinessRuleError(
                        f"You are already in the reservation queue (queue number {existing['BookingState']})."
                    )
                booked = book["NumBookinged"]
                if book["NumCanBorrow"] - booked > 0:
                    raise BusinessRuleError("Copies are available now. Please borrow the book directly instead.")
                if booked >= MAX_RESERVATIONS_PER_BOOK:
                    raise BusinessRuleError("The reservation queue for this book is full.")
                position = booked + 1
                conn.execute(
                    "INSERT INTO user_book (StudentId, BookId, BorrowTime, ReturnTime, BorrowState, BookingState) "
                    "VALUES (?, ?, ?, NULL, 0, ?)",
                    (student_id, book_id, today, position),
                )
                conn.execute(
                    "UPDATE book SET NumBookinged = NumBookinged + 1, UpdateTime = CURRENT_TIMESTAMP WHERE BookId = ?",
                    (book_id,),
                )
        except BusinessRuleError as exc:
            return False, str(exc)
        except DatabaseError:
            return False, DB_ERROR_MSG
        log_operation("RESERVE", student_id, f"book={book_id} queue={position}")
        return True, (f"Reservation successful. Your queue number is {position}. "
                      "You will be notified when a copy is returned.")

    def get_user_circulation(self, student_id):
        sid = (student_id or "").strip()
        borrowed = db_manager.execute_query(
            "SELECT u.BookId, b.BookName, u.BorrowTime FROM user_book u JOIN book b ON b.BookId = u.BookId "
            "WHERE u.StudentId = ? AND u.BorrowState = 1 ORDER BY u.BorrowTime",
            (sid,),
        )
        history = db_manager.execute_query(
            "SELECT u.BookId, b.BookName, u.BorrowTime, u.ReturnTime FROM user_book u "
            "JOIN book b ON b.BookId = u.BookId "
            "WHERE u.StudentId = ? AND u.BorrowState = 0 AND u.BookingState = 0 ORDER BY u.ReturnTime DESC",
            (sid,),
        )
        reservations = db_manager.execute_query(
            "SELECT u.BookId, b.BookName, u.BookingState FROM user_book u JOIN book b ON b.BookId = u.BookId "
            "WHERE u.StudentId = ? AND u.BookingState > 0 ORDER BY u.BookingState",
            (sid,),
        )
        return {"borrowed": borrowed, "history": history, "reservations": reservations}

    def get_ready_reservations(self, student_id):
        """Reservations whose queue position is now covered by available copies."""
        return db_manager.execute_query(
            "SELECT u.BookId, b.BookName, u.BookingState FROM user_book u JOIN book b ON b.BookId = u.BookId "
            "WHERE u.StudentId = ? AND u.BookingState > 0 AND u.BookingState <= b.NumCanBorrow "
            "ORDER BY u.BookingState",
            ((student_id or "").strip(),),
        )

    def get_book_circulation(self, book_id):
        book_id = (book_id or "").strip()
        books = db_manager.execute_query("SELECT * FROM book WHERE BookId = ?", (book_id,))
        if not books:
            return None
        loans = db_manager.execute_query(
            "SELECT StudentId, BorrowTime FROM user_book WHERE BookId = ? AND BorrowState = 1 ORDER BY BorrowTime",
            (book_id,),
        )
        queue = db_manager.execute_query(
            "SELECT StudentId, BookingState AS QueueNumber FROM user_book "
            "WHERE BookId = ? AND BookingState > 0 ORDER BY BookingState",
            (book_id,),
        )
        return {"book": books[0], "loans": loans, "reservations": queue}

    def get_all_active_loans(self):
        return db_manager.execute_query(
            "SELECT u.StudentId, u.BookId, b.BookName, u.BorrowTime FROM user_book u "
            "JOIN book b ON b.BookId = u.BookId WHERE u.BorrowState = 1 ORDER BY u.BorrowTime"
        )

    def get_reservation_queue(self):
        return db_manager.execute_query(
            "SELECT u.BookId, b.BookName, u.BookingState AS QueueNumber, u.StudentId, "
            "u.BorrowTime AS RequestedOn FROM user_book u JOIN book b ON b.BookId = u.BookId "
            "WHERE u.BookingState > 0 ORDER BY u.BookId, u.BookingState"
        )


borrow_service = BorrowService()
