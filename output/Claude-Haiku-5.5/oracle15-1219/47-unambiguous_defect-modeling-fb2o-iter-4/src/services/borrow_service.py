"""Circulation service: borrowing, returning, reserving and circulation queries."""
import datetime
import sqlite3

from config.settings import BORROW_LIMITS, LOAN_PERIOD_DAYS
from services.auth_service import auth_service
from services.book_service import book_service, remove_from_queue
from services.user_service import user_service
from utils.database import db_manager
from utils.logger import log_error, log_operation, log_system_event

DB_ERRORS = (sqlite3.Error, OSError)


def _clean(value):
    if value is None:
        return None
    text = str(value).strip()
    return text or None


def _today():
    return datetime.date.today()


def _parse_date(text):
    try:
        return datetime.datetime.strptime(str(text)[:10], "%Y-%m-%d").date()
    except (TypeError, ValueError):
        return None


def is_overdue(borrow_time, today=None):
    """A loan is overdue when it has been open for longer than LOAN_PERIOD_DAYS."""
    start = _parse_date(borrow_time)
    if start is None:
        return False
    return ((today or _today()) - start).days > LOAN_PERIOD_DAYS


def due_date(borrow_time):
    start = _parse_date(borrow_time)
    if start is None:
        return None
    return (start + datetime.timedelta(days=LOAN_PERIOD_DAYS)).isoformat()


class BorrowService:
    """Business rules for borrowing, returning and reserving books."""

    def _verify_identity(self, student_id):
        """Return (user_row, error).

        Identity verification requires an authenticated session. The account must exist,
        and a regular user may only manage their own circulation records. Administrators
        may act on any account.
        """
        current = auth_service.current_user
        if current is None:
            return None, "Authentication required: please log in before performing circulation operations."
        user = user_service.get_user_by_id(student_id)
        if user is None:
            return None, "Identity verification failed: student ID is not registered."
        if not auth_service.is_admin() and current.get("StudentId") != student_id:
            return None, "Access denied: you can only manage your own circulation records."
        return user, None

    @staticmethod
    def _limit_for(user):
        return BORROW_LIMITS["admin" if int(user.get("IsAdmin") or 0) == 1 else "user"]

    def borrow_book(self, student_id, book_id):
        """Borrow a book. Returns (bool success, str message)."""
        sid = _clean(student_id)
        bid = _clean(book_id)
        if not sid or not bid:
            return False, "Student ID and book ID are required."
        user, error = self._verify_identity(sid)
        if error:
            return False, error
        try:
            with db_manager.transaction() as tx:
                result = self._borrow_in_tx(tx, sid, bid, self._limit_for(user))
        except DB_ERRORS as exc:
            log_error("borrow_book", str(exc))
            return False, "Borrowing failed because of a database error. Please try again."
        if result[0]:
            log_operation("borrow_book", sid, f"book_id={bid}")
        return result

    def _borrow_in_tx(self, tx, sid, bid, limit):
        books = tx.query("SELECT * FROM book WHERE BookId = ?", (bid,))
        if not books:
            return False, "Book not found."
        book = books[0]
        records = tx.query("SELECT * FROM user_book WHERE StudentId = ? AND BookId = ?", (sid, bid))
        record = records[0] if records else None

        # Duplicate borrowing check
        if record and int(record["BorrowState"] or 0) == 1:
            return False, (f"You have already borrowed '{book['BookName']}'. "
                           "Please return it before borrowing it again.")

        # Borrowing limit check
        active = tx.query(
            "SELECT COUNT(*) AS c FROM user_book WHERE StudentId = ? AND BorrowState = 1", (sid,)
        )[0]["c"]
        if active >= limit:
            return False, f"Borrowing limit reached ({limit} books). Please return a book before borrowing another."

        # Inventory and reservation queue checks
        available = int(book["NumCanBorrow"] or 0)
        queued = int(book["NumBookinged"] or 0)
        position = int(record["BookingState"] or 0) if record else 0
        if position > 0:
            if available <= 0:
                return False, "No copy is available yet. Your reservation is still waiting in the queue."
            if position != 1:
                return False, f"You are reservation #{position}. Earlier reservations are served first."
        else:
            if available <= 0:
                return False, (f"Insufficient stock: '{book['BookName']}' is out of stock. "
                               "You can reserve it instead.")
            if available - queued <= 0:
                return False, (f"All available copies are reserved for {queued} waiting user(s). "
                               "Please reserve this book instead.")

        today = _today().isoformat()
        if position > 0:
            remove_from_queue(tx, sid, bid)
        if record:
            tx.update(
                "UPDATE user_book SET BorrowState = 1, BorrowTime = ?, ReturnTime = NULL, BookingState = 0, "
                "UpdateTime = CURRENT_TIMESTAMP WHERE StudentId = ? AND BookId = ?",
                (today, sid, bid),
            )
        else:
            tx.update(
                "INSERT INTO user_book (StudentId, BookId, BorrowTime, ReturnTime, BorrowState, BookingState) "
                "VALUES (?, ?, ?, NULL, 1, 0)",
                (sid, bid, today),
            )
        tx.update(
            "UPDATE book SET NumCanBorrow = NumCanBorrow - 1, UpdateTime = CURRENT_TIMESTAMP WHERE BookId = ?",
            (bid,),
        )
        due = due_date(today)
        return True, (f"Borrowed '{book['BookName']}' successfully. Borrow date: {today}, "
                      f"due date: {due}. Remaining stock: {available - 1}.")

    def return_book(self, student_id, book_id):
        """Return a borrowed book. Returns (bool success, str message)."""
        sid = _clean(student_id)
        bid = _clean(book_id)
        if not sid or not bid:
            return False, "Student ID and book ID are required."
        _, error = self._verify_identity(sid)
        if error:
            return False, error
        notified = None
        try:
            with db_manager.transaction() as tx:
                records = tx.query(
                    "SELECT * FROM user_book WHERE StudentId = ? AND BookId = ? AND BorrowState = 1", (sid, bid)
                )
                if not records:
                    result = (False, "No active loan was found for this book under this student ID.")
                else:
                    today = _today().isoformat()
                    overdue = is_overdue(records[0]["BorrowTime"])
                    tx.update(
                        "UPDATE user_book SET BorrowState = 0, ReturnTime = ?, UpdateTime = CURRENT_TIMESTAMP "
                        "WHERE StudentId = ? AND BookId = ?",
                        (today, sid, bid),
                    )
                    tx.update(
                        "UPDATE book SET NumCanBorrow = MIN(NumCanBorrow + 1, NumStorage), "
                        "UpdateTime = CURRENT_TIMESTAMP WHERE BookId = ?",
                        (bid,),
                    )
                    book = tx.query("SELECT BookName, NumCanBorrow FROM book WHERE BookId = ?", (bid,))[0]
                    queue = tx.query(
                        "SELECT StudentId FROM user_book WHERE BookId = ? AND BookingState > 0 "
                        "ORDER BY BookingState LIMIT 1",
                        (bid,),
                    )
                    message = (f"Returned '{book['BookName']}' successfully. Return date: {today}. "
                               f"Current stock: {book['NumCanBorrow']}.")
                    if overdue:
                        message += " Note: the book was returned after the loan period."
                    if queue:
                        notified = queue[0]["StudentId"]
                        message += f" Next in the reservation queue: {notified} has been notified."
                    result = (True, message)
            if result[0]:
                log_operation("return_book", sid, f"book_id={bid}")
                if notified:
                    log_system_event("reservation_notify", f"student={notified} book={bid} now available")
            return result
        except DB_ERRORS as exc:
            log_error("return_book", str(exc))
            return False, "Return failed because of a database error. Please try again."

    def reserve_book(self, student_id, book_id):
        """Join the reservation queue for a book that is out of stock. Returns (bool, message)."""
        sid = _clean(student_id)
        bid = _clean(book_id)
        if not sid or not bid:
            return False, "Student ID and book ID are required."
        _, error = self._verify_identity(sid)
        if error:
            return False, error
        try:
            with db_manager.transaction() as tx:
                books = tx.query("SELECT * FROM book WHERE BookId = ?", (bid,))
                if not books:
                    result = (False, "Book not found.")
                else:
                    book = books[0]
                    records = tx.query("SELECT * FROM user_book WHERE StudentId = ? AND BookId = ?", (sid, bid))
                    record = records[0] if records else None
                    available = int(book["NumCanBorrow"] or 0)
                    queued = int(book["NumBookinged"] or 0)
                    storage = int(book["NumStorage"] or 0)
                    if record and int(record["BorrowState"] or 0) == 1:
                        result = (False, "You are currently borrowing this book.")
                    elif record and int(record["BookingState"] or 0) > 0:
                        result = (False, f"You are already in the reservation queue "
                                         f"(queue number {record['BookingState']}).")
                    elif storage <= 0:
                        result = (False, "This book has no copies in stock, so it cannot be reserved.")
                    elif available - queued > 0:
                        result = (False, "Copies are available now. Please borrow the book instead of reserving it.")
                    elif queued >= storage:
                        result = (False, "The reservation queue for this book is full.")
                    else:
                        position = tx.query(
                            "SELECT COALESCE(MAX(BookingState), 0) AS m FROM user_book WHERE BookId = ?", (bid,)
                        )[0]["m"] + 1
                        tx.update(
                            "UPDATE book SET NumBookinged = NumBookinged + 1, UpdateTime = CURRENT_TIMESTAMP "
                            "WHERE BookId = ?",
                            (bid,),
                        )
                        if record:
                            tx.update(
                                "UPDATE user_book SET BookingState = ?, UpdateTime = CURRENT_TIMESTAMP "
                                "WHERE StudentId = ? AND BookId = ?",
                                (position, sid, bid),
                            )
                        else:
                            tx.update(
                                "INSERT INTO user_book (StudentId, BookId, BorrowTime, ReturnTime, BorrowState, "
                                "BookingState) VALUES (?, ?, ?, NULL, 0, ?)",
                                (sid, bid, _today().isoformat(), position),
                            )
                        result = (True, f"Reservation successful for '{book['BookName']}'. "
                                        f"Your queue number is {position}.")
            if result[0]:
                log_operation("reserve_book", sid, f"book_id={bid}")
            return result
        except DB_ERRORS as exc:
            log_error("reserve_book", str(exc))
            return False, "Reservation failed because of a database error. Please try again."

    def cancel_reservation(self, student_id, book_id):
        """Leave the reservation queue. Returns (bool success, str message)."""
        sid = _clean(student_id)
        bid = _clean(book_id)
        if not sid or not bid:
            return False, "Student ID and book ID are required."
        _, error = self._verify_identity(sid)
        if error:
            return False, error
        try:
            with db_manager.transaction() as tx:
                record = tx.query(
                    "SELECT * FROM user_book WHERE StudentId = ? AND BookId = ? AND BookingState > 0 "
                    "AND BorrowState = 0", (sid, bid)
                )
                if not record:
                    result = (False, "You do not have an active reservation for this book.")
                else:
                    remove_from_queue(tx, sid, bid)
                    # Reservation-only rows (never borrowed) are removed; history rows are kept.
                    tx.update(
                        "DELETE FROM user_book WHERE StudentId = ? AND BookId = ? AND ReturnTime IS NULL "
                        "AND BorrowState = 0", (sid, bid)
                    )
                    result = (True, "Your reservation has been cancelled.")
            if result[0]:
                log_operation("cancel_reservation", sid, f"book_id={bid}")
            return result
        except DB_ERRORS as exc:
            log_error("cancel_reservation", str(exc))
            return False, "Cancellation failed because of a database error."

    def get_user_circulation(self, student_id):
        """Return {'borrowed': [...], 'reserved': [...], 'history': [...]} for a user."""
        sid = _clean(student_id) or ""
        rows = db_manager.execute_query(
            "SELECT ub.StudentId, ub.BookId, ub.BorrowTime, ub.ReturnTime, ub.BorrowState, ub.BookingState, "
            "b.BookName, b.Auth FROM user_book ub JOIN book b ON b.BookId = ub.BookId "
            "WHERE ub.StudentId = ? ORDER BY ub.BorrowTime DESC",
            (sid,),
        )
        result = {"borrowed": [], "reserved": [], "history": []}
        for row in rows:
            row["Overdue"] = "Yes" if int(row["BorrowState"] or 0) == 1 and is_overdue(row["BorrowTime"]) else "No"
            if int(row["BorrowState"] or 0) == 1:
                row["DueDate"] = due_date(row["BorrowTime"])
                result["borrowed"].append(row)
            elif int(row["BookingState"] or 0) > 0:
                result["reserved"].append(row)
            elif row["ReturnTime"]:
                result["history"].append(row)
        return result

    def get_active_loans(self):
        """All currently borrowed books with borrower and overdue information."""
        rows = db_manager.execute_query(
            "SELECT ub.StudentId, ub.BookId, ub.BorrowTime, b.BookName FROM user_book ub "
            "JOIN book b ON b.BookId = ub.BookId WHERE ub.BorrowState = 1 ORDER BY ub.BorrowTime"
        )
        for row in rows:
            row["DueDate"] = due_date(row["BorrowTime"])
            row["Overdue"] = "Yes" if is_overdue(row["BorrowTime"]) else "No"
        return rows


borrow_service = BorrowService()
