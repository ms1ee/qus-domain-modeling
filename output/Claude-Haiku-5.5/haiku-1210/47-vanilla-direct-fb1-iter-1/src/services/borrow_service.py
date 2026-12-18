"""Circulation service: borrowing, returning, reserving and personal records."""
from datetime import date, timedelta

from config.settings import BORROW_LIMITS, LOAN_PERIOD_DAYS
from services.auth_service import auth_service
from utils.database import DatabaseError, db_manager
from utils.logger import log_operation


def _today():
    return date.today().isoformat()


def due_date_of(borrow_time):
    """Return the due date for a loan that started on borrow_time (YYYY-MM-DD)."""
    return date.fromisoformat(str(borrow_time)) + timedelta(days=LOAN_PERIOD_DAYS)


def assign_next_reservation(conn, book_id):
    """Hand one available copy to the first reader in the queue.

    Must be called inside an open transaction after a copy has been returned.
    Returns the student ID that received the copy, or None.
    """
    book = conn.execute("SELECT NumCanBorrow FROM book WHERE BookId = ?", (book_id,)).fetchone()
    if book is None or book["NumCanBorrow"] <= 0:
        return None
    head = conn.execute(
        "SELECT StudentId FROM user_book WHERE BookId = ? AND BookingState > 0 ORDER BY BookingState LIMIT 1",
        (book_id,),
    ).fetchone()
    if head is None:
        return None
    student_id = head["StudentId"]
    conn.execute(
        "UPDATE user_book SET BorrowState = 1, BookingState = 0, BorrowTime = ?, ReturnTime = NULL, "
        "UpdateTime = CURRENT_TIMESTAMP WHERE StudentId = ? AND BookId = ?",
        (_today(), student_id, book_id),
    )
    conn.execute(
        "UPDATE user_book SET BookingState = BookingState - 1, UpdateTime = CURRENT_TIMESTAMP "
        "WHERE BookId = ? AND BookingState > 0",
        (book_id,),
    )
    conn.execute(
        "UPDATE book SET NumStorage = NumStorage - 1, NumCanBorrow = NumCanBorrow - 1, "
        "NumBookinged = NumBookinged - 1, UpdateTime = CURRENT_TIMESTAMP WHERE BookId = ?",
        (book_id,),
    )
    log_operation("RESERVATION_FULFILLED", student_id, f"Copy of book {book_id} assigned from queue")
    return student_id


class BorrowService:
    """Business rules for borrowing, returning and reserving books."""

    def _check_identity(self, student_id):
        if not auth_service.is_logged_in():
            return False, "Authentication required: please log in before using circulation services."
        if not student_id:
            return False, "Student ID is required."
        if student_id != auth_service.current_user["StudentId"] and not auth_service.is_admin():
            return False, "You can only perform circulation actions on your own account."
        return True, ""

    def borrow_book(self, student_id, book_id):
        ok, message = self._check_identity(student_id)
        if not ok:
            return False, message
        try:
            with db_manager.transaction() as conn:
                user = conn.execute("SELECT IsAdmin FROM user WHERE StudentId = ?", (student_id,)).fetchone()
                if user is None:
                    return False, "User account not found."
                book = conn.execute(
                    "SELECT BookName, NumCanBorrow FROM book WHERE BookId = ?", (book_id,)
                ).fetchone()
                if book is None:
                    return False, f"No book with ID '{book_id}' exists."
                title = book["BookName"]
                if book["NumCanBorrow"] <= 0:
                    return False, f"'{title}' is out of stock. You can reserve it to join the queue."
                record = conn.execute(
                    "SELECT BorrowState, BookingState FROM user_book WHERE StudentId = ? AND BookId = ?",
                    (student_id, book_id),
                ).fetchone()
                if record is not None and record["BorrowState"] == 1:
                    return False, f"You have already borrowed '{title}'."
                if record is not None and record["BookingState"] > 0:
                    return False, (
                        f"You are already in the reservation queue for '{title}' "
                        f"(queue number {record['BookingState']})."
                    )
                limit = BORROW_LIMITS["admin" if user["IsAdmin"] == 1 else "user"]
                active = conn.execute(
                    "SELECT COUNT(*) AS total FROM user_book WHERE StudentId = ? AND BorrowState = 1",
                    (student_id,),
                ).fetchone()["total"]
                if active >= limit:
                    return False, f"Borrowing limit reached: at most {limit} books at a time. Return a book first."
                conn.execute(
                    "UPDATE book SET NumStorage = NumStorage - 1, NumCanBorrow = NumCanBorrow - 1, "
                    "UpdateTime = CURRENT_TIMESTAMP WHERE BookId = ?",
                    (book_id,),
                )
                if record is None:
                    conn.execute(
                        "INSERT INTO user_book (StudentId, BookId, BorrowTime, ReturnTime, BorrowState, BookingState) "
                        "VALUES (?, ?, ?, NULL, 1, 0)",
                        (student_id, book_id, _today()),
                    )
                else:
                    conn.execute(
                        "UPDATE user_book SET BorrowTime = ?, ReturnTime = NULL, BorrowState = 1, BookingState = 0, "
                        "UpdateTime = CURRENT_TIMESTAMP WHERE StudentId = ? AND BookId = ?",
                        (_today(), student_id, book_id),
                    )
        except DatabaseError:
            return False, "Borrowing failed because of a database error. Please try again."
        due = due_date_of(_today())
        log_operation("BORROW", student_id, f"Borrowed book {book_id}")
        return True, (
            f"Borrow successful: '{title}' (ID {book_id}). "
            f"Borrow date: {_today()}, due date: {due.isoformat()}."
        )

    def return_book(self, student_id, book_id):
        ok, message = self._check_identity(student_id)
        if not ok:
            return False, message
        next_student = None
        try:
            with db_manager.transaction() as conn:
                record = conn.execute(
                    "SELECT BorrowState FROM user_book WHERE StudentId = ? AND BookId = ?",
                    (student_id, book_id),
                ).fetchone()
                if record is None or record["BorrowState"] != 1:
                    return False, "This book is not currently borrowed by the selected user."
                book = conn.execute("SELECT BookName FROM book WHERE BookId = ?", (book_id,)).fetchone()
                title = book["BookName"] if book is not None else book_id
                conn.execute(
                    "UPDATE user_book SET BorrowState = 0, ReturnTime = ?, UpdateTime = CURRENT_TIMESTAMP "
                    "WHERE StudentId = ? AND BookId = ?",
                    (_today(), student_id, book_id),
                )
                conn.execute(
                    "UPDATE book SET NumStorage = NumStorage + 1, NumCanBorrow = NumCanBorrow + 1, "
                    "UpdateTime = CURRENT_TIMESTAMP WHERE BookId = ?",
                    (book_id,),
                )
                next_student = assign_next_reservation(conn, book_id)
        except DatabaseError:
            return False, "Return failed because of a database error. Please try again."
        log_operation("RETURN", student_id, f"Returned book {book_id}")
        message = f"Return successful: '{title}' returned on {_today()}."
        if next_student:
            message += f" The copy was passed to the next reader in the queue ({next_student})."
        return True, message

    def reserve_book(self, student_id, book_id):
        ok, message = self._check_identity(student_id)
        if not ok:
            return False, message
        try:
            with db_manager.transaction() as conn:
                user = conn.execute("SELECT 1 FROM user WHERE StudentId = ?", (student_id,)).fetchone()
                if user is None:
                    return False, "User account not found."
                book = conn.execute(
                    "SELECT BookName, NumCanBorrow FROM book WHERE BookId = ?", (book_id,)
                ).fetchone()
                if book is None:
                    return False, f"No book with ID '{book_id}' exists."
                title = book["BookName"]
                if book["NumCanBorrow"] > 0:
                    return False, f"'{title}' has copies available. Please borrow it instead of reserving."
                record = conn.execute(
                    "SELECT BorrowState, BookingState FROM user_book WHERE StudentId = ? AND BookId = ?",
                    (student_id, book_id),
                ).fetchone()
                if record is not None and record["BorrowState"] == 1:
                    return False, f"You currently have '{title}' on loan."
                if record is not None and record["BookingState"] > 0:
                    return False, (
                        f"You are already in the queue for '{title}' (queue number {record['BookingState']})."
                    )
                on_loan = conn.execute(
                    "SELECT COUNT(*) AS total FROM user_book WHERE BookId = ? AND BorrowState = 1",
                    (book_id,),
                ).fetchone()["total"]
                queued = conn.execute(
                    "SELECT COUNT(*) AS total FROM user_book WHERE BookId = ? AND BookingState > 0",
                    (book_id,),
                ).fetchone()["total"]
                if queued >= on_loan:
                    return False, (
                        "The reservation queue for this book is full; no more reservations are accepted right now."
                    )
                position = queued + 1
                if record is None:
                    conn.execute(
                        "INSERT INTO user_book (StudentId, BookId, BorrowTime, ReturnTime, BorrowState, BookingState) "
                        "VALUES (?, ?, ?, NULL, 0, ?)",
                        (student_id, book_id, _today(), position),
                    )
                else:
                    conn.execute(
                        "UPDATE user_book SET BookingState = ?, UpdateTime = CURRENT_TIMESTAMP "
                        "WHERE StudentId = ? AND BookId = ?",
                        (position, student_id, book_id),
                    )
                conn.execute(
                    "UPDATE book SET NumBookinged = NumBookinged + 1, UpdateTime = CURRENT_TIMESTAMP WHERE BookId = ?",
                    (book_id,),
                )
        except DatabaseError:
            return False, "Reservation failed because of a database error. Please try again."
        log_operation("RESERVE", student_id, f"Reserved book {book_id} at queue position {position}")
        return True, f"Reservation successful for '{title}'. Your queue number is {position}."

    def cancel_reservation(self, student_id, book_id):
        ok, message = self._check_identity(student_id)
        if not ok:
            return False, message
        try:
            with db_manager.transaction() as conn:
                record = conn.execute(
                    "SELECT BookingState, ReturnTime FROM user_book WHERE StudentId = ? AND BookId = ?",
                    (student_id, book_id),
                ).fetchone()
                if record is None or record["BookingState"] == 0:
                    return False, "You have no reservation for this book."
                position = record["BookingState"]
                if record["ReturnTime"] is None:
                    conn.execute(
                        "DELETE FROM user_book WHERE StudentId = ? AND BookId = ?", (student_id, book_id)
                    )
                else:
                    conn.execute(
                        "UPDATE user_book SET BookingState = 0, UpdateTime = CURRENT_TIMESTAMP "
                        "WHERE StudentId = ? AND BookId = ?",
                        (student_id, book_id),
                    )
                conn.execute(
                    "UPDATE user_book SET BookingState = BookingState - 1, UpdateTime = CURRENT_TIMESTAMP "
                    "WHERE BookId = ? AND BookingState > ?",
                    (book_id, position),
                )
                conn.execute(
                    "UPDATE book SET NumBookinged = NumBookinged - 1, UpdateTime = CURRENT_TIMESTAMP WHERE BookId = ?",
                    (book_id,),
                )
        except DatabaseError:
            return False, "Cancellation failed because of a database error."
        log_operation("RESERVATION_CANCEL", student_id, f"Cancelled reservation for book {book_id}")
        return True, "Reservation cancelled."

    def get_user_records(self, student_id):
        """Return {'current', 'reservations', 'history'} lists, or None on database error."""
        try:
            rows = db_manager.execute_query(
                "SELECT ub.StudentId, ub.BookId, ub.BorrowTime, ub.ReturnTime, ub.BorrowState, "
                "ub.BookingState, b.BookName FROM user_book ub JOIN book b ON b.BookId = ub.BookId "
                "WHERE ub.StudentId = ? ORDER BY ub.BorrowTime DESC",
                (student_id,),
            )
        except DatabaseError:
            return None
        result = {"current": [], "reservations": [], "history": []}
        today = date.today()
        for row in rows:
            if row["BorrowState"] == 1:
                due = due_date_of(row["BorrowTime"])
                row["DueDate"] = due.isoformat()
                row["Overdue"] = today > due
                result["current"].append(row)
            elif row["BookingState"] > 0:
                result["reservations"].append(row)
            elif row["ReturnTime"]:
                result["history"].append(row)
        return result


borrow_service = BorrowService()
