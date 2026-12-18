"""Circulation service: borrowing, returning, reserving and loan history."""
from datetime import date, timedelta

from config.settings import BORROW_LIMITS, LOAN_PERIOD_DAYS
from services.context import current_actor
from services.reservation_queue import (
    cancel_reservation,
    count_active_loans,
    count_user_loans,
    get_reservation,
    next_in_queue,
)
from services.user_service import user_service
from utils.database import DatabaseError, db_manager
from utils.logger import log_error, log_operation


def _parse_date(text):
    try:
        return date.fromisoformat(str(text)[:10])
    except (TypeError, ValueError):
        return None


def _due_date(borrow_time):
    start = _parse_date(borrow_time)
    return start + timedelta(days=LOAN_PERIOD_DAYS) if start else None


def _annotate(rows):
    """Add DueDate and Overdue columns to loan rows."""
    today = date.today()
    for row in rows:
        due = _due_date(row.get("BorrowTime"))
        row["DueDate"] = due.isoformat() if due else "-"
        is_loan = int(row.get("BorrowState") or 0) == 1
        row["Overdue"] = "YES" if (is_loan and due and today > due) else "no"
    return rows


class BorrowService:
    """Business rules for loans, returns and reservations."""

    @staticmethod
    def _query(sql, params=()):
        try:
            return db_manager.execute_query(sql, params)
        except DatabaseError:
            return []

    @staticmethod
    def borrow_limit_for(user):
        return BORROW_LIMITS["admin" if int(user.get("IsAdmin") or 0) == 1 else "user"]

    def borrow_book(self, student_id, book_id):
        sid = str(student_id or "").strip()
        bid = str(book_id or "").strip()
        if not sid or not bid:
            return False, "Student ID and book ID are required."
        user = user_service.get_user_by_id(sid)
        if user is None:
            return False, "Identity verification failed: this student ID is not registered."
        limit = self.borrow_limit_for(user)
        result = (False, "Borrowing failed.")
        try:
            with db_manager.transaction() as cur:
                cur.execute("SELECT * FROM book WHERE BookId = ?", (bid,))
                row = cur.fetchone()
                if row is None:
                    result = (False, "Book not found. Please check the book ID.")
                else:
                    book = dict(row)
                    reservation = get_reservation(cur, sid, bid)
                    if reservation and int(reservation["BorrowState"] or 0) == 1:
                        result = (False, "Duplicate borrowing: you already have this book on loan.")
                    elif count_user_loans(cur, sid) >= limit:
                        result = (False, f"Borrowing limit reached: at most {limit} books at a time for your account type.")
                    else:
                        avail = int(book["NumCanBorrow"] or 0)
                        booked = int(book["NumBookinged"] or 0)
                        position = int(reservation["BookingState"] or 0) if reservation else 0
                        if avail <= 0:
                            result = (False, "Insufficient stock: no copies are available. You may reserve the book instead.")
                        elif position != 1 and avail <= booked:
                            result = (False, "All available copies are held for users earlier in the reservation queue.")
                        else:
                            if position > 0:
                                cancel_reservation(cur, sid, bid)
                            today = date.today().isoformat()
                            if reservation is not None:
                                cur.execute(
                                    "UPDATE user_book SET BorrowTime = ?, ReturnTime = NULL, BorrowState = 1, "
                                    "BookingState = 0, UpdateTime = CURRENT_TIMESTAMP WHERE StudentId = ? AND BookId = ?",
                                    (today, sid, bid),
                                )
                            else:
                                cur.execute(
                                    "INSERT INTO user_book (StudentId, BookId, BorrowTime, ReturnTime, BorrowState, BookingState) "
                                    "VALUES (?, ?, ?, NULL, 1, 0)",
                                    (sid, bid, today),
                                )
                            cur.execute(
                                "UPDATE book SET NumStorage = NumStorage - 1, NumCanBorrow = NumCanBorrow - 1, "
                                "UpdateTime = CURRENT_TIMESTAMP WHERE BookId = ?",
                                (bid,),
                            )
                            due = date.today() + timedelta(days=LOAN_PERIOD_DAYS)
                            result = (True, f"Borrowing successful! '{book['BookName']}' is due on {due.isoformat()}.")
        except DatabaseError:
            return False, "Borrowing failed due to a database error. Please try again."
        if result[0]:
            log_operation("borrow", current_actor(), f"student={sid} book={bid}")
        return result

    def return_book(self, student_id, book_id):
        sid = str(student_id or "").strip()
        bid = str(book_id or "").strip()
        if not sid or not bid:
            return False, "Student ID and book ID are required."
        result = (False, "No active loan was found for this student and book.")
        next_user = None
        try:
            with db_manager.transaction() as cur:
                rec = get_reservation(cur, sid, bid)
                if rec and int(rec["BorrowState"] or 0) == 1:
                    today = date.today()
                    cur.execute(
                        "UPDATE user_book SET BorrowState = 0, ReturnTime = ?, UpdateTime = CURRENT_TIMESTAMP "
                        "WHERE StudentId = ? AND BookId = ?",
                        (today.isoformat(), sid, bid),
                    )
                    cur.execute(
                        "UPDATE book SET NumStorage = NumStorage + 1, NumCanBorrow = NumCanBorrow + 1, "
                        "UpdateTime = CURRENT_TIMESTAMP WHERE BookId = ?",
                        (bid,),
                    )
                    nxt = next_in_queue(cur, bid)
                    next_user = nxt["StudentId"] if nxt else None
                    message = "Book returned successfully."
                    borrowed_on = _parse_date(rec.get("BorrowTime"))
                    if borrowed_on:
                        days = (today - borrowed_on).days
                        if days > LOAN_PERIOD_DAYS:
                            message += f" It was returned {days - LOAN_PERIOD_DAYS} day(s) after the due date."
                    result = (True, message)
        except DatabaseError:
            return False, "Return failed due to a database error. Please try again."
        if result[0] and next_user:
            log_operation("reservation notice", next_user, f"book {bid} is available for pickup")
            result = (True, result[1] + f" Reservation notice: student {next_user} is next in the queue.")
        if result[0]:
            log_operation("return", current_actor(), f"student={sid} book={bid}")
        return result

    def reserve_book(self, student_id, book_id):
        sid = str(student_id or "").strip()
        bid = str(book_id or "").strip()
        if not sid or not bid:
            return False, "Student ID and book ID are required."
        if user_service.get_user_by_id(sid) is None:
            return False, "Identity verification failed: this student ID is not registered."
        result = (False, "Reservation failed.")
        try:
            with db_manager.transaction() as cur:
                cur.execute("SELECT * FROM book WHERE BookId = ?", (bid,))
                row = cur.fetchone()
                if row is None:
                    result = (False, "Book not found. Please check the book ID.")
                else:
                    book = dict(row)
                    rec = get_reservation(cur, sid, bid)
                    if rec and int(rec["BorrowState"] or 0) == 1:
                        result = (False, "You already have this book on loan.")
                    elif rec and int(rec["BookingState"] or 0) > 0:
                        result = (False, f"You are already in the reservation queue at position {rec['BookingState']}.")
                    elif int(book["NumCanBorrow"] or 0) > 0:
                        result = (False, "Copies are currently available. Please borrow the book directly.")
                    else:
                        loans = count_active_loans(cur, bid)
                        total = int(book["NumStorage"] or 0) + loans
                        booked = int(book["NumBookinged"] or 0)
                        if booked >= total:
                            result = (False, "The reservation queue for this book is full.")
                        else:
                            position = booked + 1
                            if rec is not None:
                                cur.execute(
                                    "UPDATE user_book SET BookingState = ?, UpdateTime = CURRENT_TIMESTAMP "
                                    "WHERE StudentId = ? AND BookId = ?",
                                    (position, sid, bid),
                                )
                            else:
                                cur.execute(
                                    "INSERT INTO user_book (StudentId, BookId, BorrowTime, ReturnTime, BorrowState, BookingState) "
                                    "VALUES (?, ?, ?, NULL, 0, ?)",
                                    (sid, bid, date.today().isoformat(), position),
                                )
                            cur.execute(
                                "UPDATE book SET NumBookinged = NumBookinged + 1, UpdateTime = CURRENT_TIMESTAMP "
                                "WHERE BookId = ?",
                                (bid,),
                            )
                            result = (True, f"Reservation successful for '{book['BookName']}'. Your queue number is {position}.")
        except DatabaseError:
            return False, "Reservation failed due to a database error. Please try again."
        if result[0]:
            log_operation("reserve", current_actor(), f"student={sid} book={bid}")
        return result

    def get_user_history(self, student_id):
        """Return current loans, reservations and past records for a user."""
        sid = str(student_id or "").strip()
        rows = self._query(
            "SELECT ub.BookId, b.BookName, ub.BorrowTime, ub.ReturnTime, ub.BorrowState, ub.BookingState "
            "FROM user_book ub JOIN book b ON b.BookId = ub.BookId "
            "WHERE ub.StudentId = ? ORDER BY ub.BorrowTime DESC",
            (sid,),
        )
        current, reservations, past = [], [], []
        for row in _annotate(rows):
            if int(row["BorrowState"] or 0) == 1:
                current.append(row)
            elif int(row["BookingState"] or 0) > 0:
                row["QueuePosition"] = row["BookingState"]
                reservations.append(row)
            elif row.get("ReturnTime"):
                past.append(row)
        return {"current": current, "reservations": reservations, "past": past}

    def list_active_loans(self):
        """All current loans with borrower and due date information."""
        return _annotate(self._query(
            "SELECT ub.StudentId, u.Name, ub.BookId, b.BookName, ub.BorrowTime "
            "FROM user_book ub JOIN user u ON u.StudentId = ub.StudentId "
            "JOIN book b ON b.BookId = ub.BookId WHERE ub.BorrowState = 1 ORDER BY ub.BorrowTime"
        ))

    def list_overdue_loans(self):
        return [row for row in self.list_active_loans() if row["Overdue"] == "YES"]

    def list_reservations(self):
        """All reservation queue entries, ordered by book and queue position."""
        rows = self._query(
            "SELECT ub.BookId, b.BookName, ub.BookingState AS QueuePosition, ub.StudentId, u.Name "
            "FROM user_book ub JOIN user u ON u.StudentId = ub.StudentId "
            "JOIN book b ON b.BookId = ub.BookId WHERE ub.BookingState > 0 "
            "ORDER BY ub.BookId, ub.BookingState"
        )
        return rows


borrow_service = BorrowService()
