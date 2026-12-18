"""Circulation service: borrowing, returning, reservations and circulation queries."""
from datetime import date, timedelta

from config.settings import (LOAN_PERIOD_DAYS, MAX_BORROW_ADMIN, MAX_BORROW_REGULAR,
                             MAX_COPIES_PER_USER_PER_BOOK)
from utils.database import DB_ERRORS, db_manager
from utils.logger import log_error, log_operation
from utils.validators import validator


def _text(value):
    return "" if value is None else str(value).strip()


def _today_str():
    return date.today().isoformat()


def _due_date_str(borrow_date):
    start = date.fromisoformat(str(borrow_date)[:10])
    return (start + timedelta(days=LOAN_PERIOD_DAYS)).isoformat()


def _renumber_queue(conn, book_id):
    """Keep reservation queue numbers consecutive (1..N) for a book."""
    rows = conn.execute(
        "SELECT RecordId FROM user_book WHERE BookId = ? AND BookingState > 0 ORDER BY BookingState, RecordId",
        (book_id,),
    ).fetchall()
    for position, row in enumerate(rows, start=1):
        conn.execute("UPDATE user_book SET BookingState = ? WHERE RecordId = ?", (position, row["RecordId"]))


def process_reservation_queue(conn, book_id):
    """Assign available copies to queued reservations in first-come order.

    Must be called inside a transaction. Returns notification messages.
    Note: the loan limit is not re-checked when a reserved copy is assigned.
    """
    messages = []
    book = conn.execute("SELECT NumCanBorrow, NumBookinged FROM book WHERE BookId = ?", (book_id,)).fetchone()
    if book is None:
        return messages
    available = book["NumCanBorrow"]
    queued = book["NumBookinged"]
    today = _today_str()
    while available > 0 and queued > 0:
        head = conn.execute(
            "SELECT RecordId, StudentId FROM user_book WHERE BookId = ? AND BookingState > 0 "
            "ORDER BY BookingState, RecordId LIMIT 1",
            (book_id,),
        ).fetchone()
        if head is None:
            break
        conn.execute(
            "UPDATE user_book SET BorrowState = 1, BookingState = 0, BorrowTime = ?, ReturnTime = NULL, "
            "UpdateTime = CURRENT_TIMESTAMP WHERE RecordId = ?",
            (today, head["RecordId"]),
        )
        available -= 1
        queued -= 1
        messages.append(f"Reserved copy of {book_id} assigned to student {head['StudentId']} (notification recorded).")
        log_operation("reservation_fulfilled", head["StudentId"], f"book {book_id} assigned from reservation queue")
    conn.execute(
        "UPDATE book SET NumCanBorrow = ?, NumBookinged = ?, UpdateTime = CURRENT_TIMESTAMP WHERE BookId = ?",
        (available, queued, book_id),
    )
    _renumber_queue(conn, book_id)
    return messages


class BorrowService:
    """Borrowing, returning and reservation operations plus circulation queries."""

    @staticmethod
    def _loan_limit(is_admin):
        return MAX_BORROW_ADMIN if is_admin else MAX_BORROW_REGULAR

    def borrow_book(self, student_id, book_id):
        sid = _text(student_id)
        bid = _text(book_id)
        ok, error = validator.validate_student_id(sid)
        if not ok:
            return False, error
        ok, error = validator.validate_book_id(bid)
        if not ok:
            return False, error
        try:
            with db_manager.transaction() as conn:
                user = conn.execute("SELECT StudentId, IsAdmin FROM user WHERE StudentId = ?", (sid,)).fetchone()
                if user is None:
                    return False, ("Authentication failed: student ID is not registered. "
                                   "Please register and log in before borrowing.")
                book = conn.execute("SELECT BookName, NumCanBorrow FROM book WHERE BookId = ?", (bid,)).fetchone()
                if book is None:
                    return False, f"Book ID {bid} was not found."
                same = conn.execute(
                    "SELECT COUNT(*) AS total FROM user_book WHERE StudentId = ? AND BookId = ? AND BorrowState = 1",
                    (sid, bid),
                ).fetchone()["total"]
                if same >= MAX_COPIES_PER_USER_PER_BOOK:
                    return False, (f"Duplicate borrowing blocked: this book is already borrowed by the current user "
                                   f"({same} copies). The limit is {MAX_COPIES_PER_USER_PER_BOOK} copies per user.")
                if book["NumCanBorrow"] <= 0:
                    return False, (f"Insufficient stock: '{book['BookName']}' has no copies available. "
                                   "You can reserve it instead.")
                total = conn.execute(
                    "SELECT COUNT(*) AS total FROM user_book WHERE StudentId = ? AND BorrowState = 1",
                    (sid,),
                ).fetchone()["total"]
                limit = self._loan_limit(int(user["IsAdmin"] or 0) == 1)
                if total >= limit:
                    return False, f"Borrowing limit reached: you may hold at most {limit} books. Return a book first."
                today = _today_str()
                conn.execute(
                    "INSERT INTO user_book (StudentId, BookId, BorrowTime, ReturnTime, BorrowState, BookingState) "
                    "VALUES (?, ?, ?, NULL, 1, 0)",
                    (sid, bid, today),
                )
                conn.execute(
                    "UPDATE book SET NumCanBorrow = NumCanBorrow - 1, UpdateTime = CURRENT_TIMESTAMP WHERE BookId = ?",
                    (bid,),
                )
                message = (f"Borrowed '{book['BookName']}' successfully. Borrow date: {today}; "
                           f"due date: {_due_date_str(today)}.")
        except DB_ERRORS as exc:
            log_error("borrow_book", str(exc))
            return False, "Borrowing failed due to a database error. Please try again."
        log_operation("borrow_book", sid, f"borrowed book {bid}")
        return True, message

    def return_book(self, student_id, book_id):
        sid = _text(student_id)
        bid = _text(book_id)
        ok, error = validator.validate_student_id(sid)
        if not ok:
            return False, error
        ok, error = validator.validate_book_id(bid)
        if not ok:
            return False, error
        try:
            with db_manager.transaction() as conn:
                loan = conn.execute(
                    "SELECT RecordId, BorrowTime FROM user_book WHERE StudentId = ? AND BookId = ? "
                    "AND BorrowState = 1 ORDER BY BorrowTime, RecordId LIMIT 1",
                    (sid, bid),
                ).fetchone()
                if loan is None:
                    return False, "No active loan of this book was found for this student ID."
                today = _today_str()
                conn.execute(
                    "UPDATE user_book SET BorrowState = 0, ReturnTime = ?, UpdateTime = CURRENT_TIMESTAMP "
                    "WHERE RecordId = ?",
                    (today, loan["RecordId"]),
                )
                conn.execute(
                    "UPDATE book SET NumCanBorrow = NumCanBorrow + 1, UpdateTime = CURRENT_TIMESTAMP WHERE BookId = ?",
                    (bid,),
                )
                notices = process_reservation_queue(conn, bid)
                days_late = (date.today() - date.fromisoformat(str(loan["BorrowTime"])[:10])).days - LOAN_PERIOD_DAYS
        except DB_ERRORS as exc:
            log_error("return_book", str(exc))
            return False, "Return failed due to a database error. Please try again."
        message = f"Book returned successfully. Return date: {today}."
        if days_late > 0:
            message += f" Note: the book was returned {days_late} day(s) after the due date."
        for notice in notices:
            message += f"\n  {notice}"
        log_operation("return_book", sid, f"returned book {bid}")
        return True, message

    def reserve_book(self, student_id, book_id):
        sid = _text(student_id)
        bid = _text(book_id)
        ok, error = validator.validate_student_id(sid)
        if not ok:
            return False, error
        ok, error = validator.validate_book_id(bid)
        if not ok:
            return False, error
        try:
            with db_manager.transaction() as conn:
                user = conn.execute("SELECT StudentId FROM user WHERE StudentId = ?", (sid,)).fetchone()
                if user is None:
                    return False, "Student ID not found. Please register first."
                book = conn.execute(
                    "SELECT BookName, NumStorage, NumCanBorrow, NumBookinged FROM book WHERE BookId = ?",
                    (bid,),
                ).fetchone()
                if book is None:
                    return False, f"Book ID {bid} was not found."
                name = book["BookName"]
                if book["NumCanBorrow"] > 0:
                    return False, f"'{name}' is currently available. Please borrow it directly instead."
                existing = conn.execute(
                    "SELECT COUNT(*) AS total FROM user_book WHERE StudentId = ? AND BookId = ? "
                    "AND (BorrowState = 1 OR BookingState > 0)",
                    (sid, bid),
                ).fetchone()["total"]
                if existing:
                    return False, "You already have an active loan or reservation for this book."
                if book["NumBookinged"] >= book["NumStorage"]:
                    return False, "The reservation queue is full; reservations cannot exceed the stock quantity."
                queue_number = book["NumBookinged"] + 1
                conn.execute(
                    "INSERT INTO user_book (StudentId, BookId, BorrowTime, ReturnTime, BorrowState, BookingState) "
                    "VALUES (?, ?, ?, NULL, 0, ?)",
                    (sid, bid, _today_str(), queue_number),
                )
                conn.execute(
                    "UPDATE book SET NumBookinged = ?, UpdateTime = CURRENT_TIMESTAMP WHERE BookId = ?",
                    (queue_number, bid),
                )
                message = f"Reservation successful for '{name}'. Your queue number is {queue_number}."
        except DB_ERRORS as exc:
            log_error("reserve_book", str(exc))
            return False, "Reservation failed due to a database error. Please try again."
        log_operation("reserve_book", sid, f"reserved book {bid} at queue position {queue_number}")
        return True, message

    def cancel_reservation(self, student_id, book_id):
        sid = _text(student_id)
        bid = _text(book_id)
        ok, error = validator.validate_student_id(sid)
        if not ok:
            return False, error
        ok, error = validator.validate_book_id(bid)
        if not ok:
            return False, error
        try:
            with db_manager.transaction() as conn:
                reservation = conn.execute(
                    "SELECT RecordId FROM user_book WHERE StudentId = ? AND BookId = ? AND BookingState > 0",
                    (sid, bid),
                ).fetchone()
                if reservation is None:
                    return False, "No active reservation for this book was found for this student ID."
                conn.execute("DELETE FROM user_book WHERE RecordId = ?", (reservation["RecordId"],))
                conn.execute(
                    "UPDATE book SET NumBookinged = MAX(NumBookinged - 1, 0), UpdateTime = CURRENT_TIMESTAMP "
                    "WHERE BookId = ?",
                    (bid,),
                )
                _renumber_queue(conn, bid)
        except DB_ERRORS as exc:
            log_error("cancel_reservation", str(exc))
            return False, "Cancellation failed due to a database error."
        log_operation("cancel_reservation", sid, f"cancelled reservation for book {bid}")
        return True, "Reservation cancelled."

    def get_user_history(self, student_id):
        """Return {'current': [...], 'past': [...], 'reservations': [...]} for one user."""
        sid = _text(student_id)
        today = _today_str()
        current = db_manager.execute_query(
            "SELECT ub.BookId, b.BookName, ub.BorrowTime FROM user_book ub "
            "JOIN book b ON b.BookId = ub.BookId "
            "WHERE ub.StudentId = ? AND ub.BorrowState = 1 ORDER BY ub.BorrowTime, ub.RecordId",
            (sid,),
        )
        for item in current:
            item["DueDate"] = _due_date_str(item["BorrowTime"])
            item["Status"] = "OVERDUE" if today > item["DueDate"] else "On loan"
        past = db_manager.execute_query(
            "SELECT ub.BookId, b.BookName, ub.BorrowTime, ub.ReturnTime FROM user_book ub "
            "JOIN book b ON b.BookId = ub.BookId "
            "WHERE ub.StudentId = ? AND ub.BorrowState = 0 AND ub.BookingState = 0 AND ub.ReturnTime IS NOT NULL "
            "ORDER BY ub.ReturnTime DESC, ub.RecordId DESC",
            (sid,),
        )
        reservations = db_manager.execute_query(
            "SELECT ub.BookId, b.BookName, ub.BookingState AS QueueNumber FROM user_book ub "
            "JOIN book b ON b.BookId = ub.BookId "
            "WHERE ub.StudentId = ? AND ub.BookingState > 0 ORDER BY ub.BookingState",
            (sid,),
        )
        return {"current": current, "past": past, "reservations": reservations}

    def get_book_status(self, book_id):
        """Return book details with active loans and reservation queue, or None."""
        bid = _text(book_id)
        rows = db_manager.execute_query("SELECT * FROM book WHERE BookId = ?", (bid,))
        if not rows:
            return None
        loans = db_manager.execute_query(
            "SELECT ub.StudentId, u.Name, ub.BorrowTime FROM user_book ub "
            "JOIN user u ON u.StudentId = ub.StudentId "
            "WHERE ub.BookId = ? AND ub.BorrowState = 1 ORDER BY ub.BorrowTime, ub.RecordId",
            (bid,),
        )
        reservations = db_manager.execute_query(
            "SELECT ub.StudentId, u.Name, ub.BookingState AS QueueNumber FROM user_book ub "
            "JOIN user u ON u.StudentId = ub.StudentId "
            "WHERE ub.BookId = ? AND ub.BookingState > 0 ORDER BY ub.BookingState",
            (bid,),
        )
        return {"book": rows[0], "loans": loans, "reservations": reservations}

    def list_active_loans(self):
        """All active loans across users (administrator view)."""
        today = _today_str()
        loans = db_manager.execute_query(
            "SELECT ub.StudentId, u.Name, ub.BookId, b.BookName, ub.BorrowTime FROM user_book ub "
            "JOIN user u ON u.StudentId = ub.StudentId JOIN book b ON b.BookId = ub.BookId "
            "WHERE ub.BorrowState = 1 ORDER BY ub.BorrowTime, ub.RecordId"
        )
        for loan in loans:
            loan["DueDate"] = _due_date_str(loan["BorrowTime"])
            loan["Status"] = "OVERDUE" if today > loan["DueDate"] else "On loan"
        return loans

    def list_reservations(self):
        """All pending reservations across books (administrator view)."""
        return db_manager.execute_query(
            "SELECT ub.StudentId, u.Name, ub.BookId, b.BookName, ub.BookingState AS QueueNumber FROM user_book ub "
            "JOIN user u ON u.StudentId = ub.StudentId JOIN book b ON b.BookId = ub.BookId "
            "WHERE ub.BookingState > 0 ORDER BY ub.BookId, ub.BookingState"
        )


borrow_service = BorrowService()
