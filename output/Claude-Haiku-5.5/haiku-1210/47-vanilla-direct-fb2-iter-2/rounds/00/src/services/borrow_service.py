"""Circulation service: borrowing, returning, reserving and circulation queries."""
from datetime import date, datetime

from config.settings import DATE_FORMAT, LOAN_LIMITS, LOAN_PERIOD_DAYS
from services.auth_service import auth_service
from utils.database import db_manager
from utils.logger import log_error, log_operation


def is_overdue(borrow_time) -> bool:
    """True when a loan started more than LOAN_PERIOD_DAYS ago."""
    try:
        start = datetime.strptime(str(borrow_time), DATE_FORMAT).date()
    except (ValueError, TypeError):
        return False
    return (date.today() - start).days > LOAN_PERIOD_DAYS


def _one(cur, sql, params=()):
    cur.execute(sql, params)
    row = cur.fetchone()
    return dict(row) if row is not None else None


def remove_reservation(cur, student_id, book_id) -> bool:
    """Remove a student's reservation from the queue and renumber the remaining entries.

    Must be called inside an open transaction using the given cursor.
    """
    row = _one(cur, "SELECT BookingState FROM user_book WHERE StudentId = ? AND BookId = ?",
               (student_id, book_id))
    if row is None or int(row["BookingState"] or 0) <= 0:
        return False
    position = int(row["BookingState"])
    cur.execute("UPDATE user_book SET BookingState = 0 WHERE StudentId = ? AND BookId = ?",
                (student_id, book_id))
    cur.execute("UPDATE user_book SET BookingState = BookingState - 1 WHERE BookId = ? AND BookingState > ?",
                (book_id, position))
    cur.execute(
        "UPDATE book SET NumBookinged = CASE WHEN NumBookinged > 0 THEN NumBookinged - 1 ELSE 0 END "
        "WHERE BookId = ?",
        (book_id,),
    )
    return True


class BorrowService:
    """Business rules for borrowing, returning and reserving books."""

    @staticmethod
    def _check_identity(student_id):
        user = auth_service.current_user
        if user is None:
            return False, "Authentication required: please log in before using circulation functions."
        if int(user.get("IsAdmin") or 0) or user["StudentId"] == str(student_id):
            return True, ""
        return False, "You can only perform circulation actions on your own account."

    def borrow_book(self, student_id, book_id):
        """Borrow a book. Checks: identity, stock, duplicate loan, borrowing limit."""
        ok, message = self._check_identity(student_id)
        if not ok:
            return False, message
        student_id = str(student_id)
        actor = auth_service.current_student_id() or "anonymous"
        today = date.today().strftime(DATE_FORMAT)
        try:
            with db_manager.transaction() as cur:
                user = _one(cur, "SELECT * FROM user WHERE StudentId = ?", (student_id,))
                if user is None:
                    return False, "Student ID not found."
                book = _one(cur, "SELECT * FROM book WHERE BookId = ?", (book_id,))
                if book is None:
                    return False, "Book ID not found."
                if int(book["NumCanBorrow"] or 0) <= 0:
                    return False, (f"Insufficient stock: '{book['BookName']}' has no copies available. "
                                   "You may reserve it instead.")
                existing = _one(cur, "SELECT * FROM user_book WHERE StudentId = ? AND BookId = ?",
                                (student_id, book_id))
                if existing and int(existing["BorrowState"] or 0) == 1:
                    return False, "You have already borrowed this book."
                limit = LOAN_LIMITS["admin" if int(user["IsAdmin"] or 0) else "user"]
                active = _one(cur, "SELECT COUNT(*) AS c FROM user_book WHERE StudentId = ? AND BorrowState = 1",
                              (student_id,))["c"]
                if active >= limit:
                    return False, f"Borrowing limit reached: at most {limit} books can be borrowed at once."

                cur.execute(
                    "UPDATE book SET NumStorage = NumStorage - 1, NumCanBorrow = NumCanBorrow - 1 "
                    "WHERE BookId = ? AND NumCanBorrow > 0",
                    (book_id,),
                )
                if cur.rowcount != 1:
                    return False, "Insufficient stock: no copies available right now."
                if existing and int(existing["BookingState"] or 0) > 0:
                    remove_reservation(cur, student_id, book_id)
                if existing:
                    cur.execute(
                        "UPDATE user_book SET BorrowTime = ?, ReturnTime = NULL, BorrowState = 1, BookingState = 0 "
                        "WHERE StudentId = ? AND BookId = ?",
                        (today, student_id, book_id),
                    )
                else:
                    cur.execute(
                        "INSERT INTO user_book (StudentId, BookId, BorrowTime, ReturnTime, BorrowState, BookingState) "
                        "VALUES (?, ?, ?, NULL, 1, 0)",
                        (student_id, book_id, today),
                    )
            log_operation("BORROW", actor, f"student={student_id} book={book_id}")
            return True, (f"Borrowed '{book['BookName']}' successfully. Borrow date: {today}. "
                          f"Please return it within {LOAN_PERIOD_DAYS} days.")
        except Exception as exc:
            log_error("BORROW", str(exc))
            return False, "Borrowing failed due to a system error. No changes were made."

    def return_book(self, student_id, book_id):
        """Return a borrowed book, restore stock and notify the next reservation in the queue."""
        ok, message = self._check_identity(student_id)
        if not ok:
            return False, message
        student_id = str(student_id)
        actor = auth_service.current_student_id() or "anonymous"
        today = date.today().strftime(DATE_FORMAT)
        try:
            with db_manager.transaction() as cur:
                record = _one(cur, "SELECT * FROM user_book WHERE StudentId = ? AND BookId = ? AND BorrowState = 1",
                              (student_id, book_id))
                if record is None:
                    return False, "No active loan for this book was found on this account."
                book = _one(cur, "SELECT BookName FROM book WHERE BookId = ?", (book_id,))
                cur.execute(
                    "UPDATE user_book SET BorrowState = 0, ReturnTime = ? WHERE StudentId = ? AND BookId = ?",
                    (today, student_id, book_id),
                )
                cur.execute(
                    "UPDATE book SET NumStorage = NumStorage + 1, NumCanBorrow = NumCanBorrow + 1 WHERE BookId = ?",
                    (book_id,),
                )
                next_user = _one(
                    cur,
                    "SELECT StudentId FROM user_book WHERE BookId = ? AND BookingState > 0 "
                    "ORDER BY BookingState LIMIT 1",
                    (book_id,),
                )
            title = book["BookName"] if book else book_id
            log_operation("RETURN", actor, f"student={student_id} book={book_id}")
            message = f"'{title}' returned successfully on {today}. Stock has been updated."
            if next_user:
                notified = next_user["StudentId"]
                log_operation("RESERVATION_NOTIFY", actor, f"book={book_id} notified student={notified}")
                message += (f" Next in the reservation queue: {notified}; this user has been notified "
                            "that the book is available.")
            return True, message
        except Exception as exc:
            log_error("RETURN", str(exc))
            return False, "Return failed due to a system error. No changes were made."

    def reserve_book(self, student_id, book_id):
        """Place a reservation on a book that is currently out of stock."""
        ok, message = self._check_identity(student_id)
        if not ok:
            return False, message
        student_id = str(student_id)
        actor = auth_service.current_student_id() or "anonymous"
        today = date.today().strftime(DATE_FORMAT)
        try:
            with db_manager.transaction() as cur:
                user = _one(cur, "SELECT StudentId FROM user WHERE StudentId = ?", (student_id,))
                if user is None:
                    return False, "Student ID not found."
                book = _one(cur, "SELECT * FROM book WHERE BookId = ?", (book_id,))
                if book is None:
                    return False, "Book ID not found."
                existing = _one(cur, "SELECT * FROM user_book WHERE StudentId = ? AND BookId = ?",
                                (student_id, book_id))
                if existing and int(existing["BorrowState"] or 0) == 1:
                    return False, "You are currently borrowing this book; no reservation is needed."
                if existing and int(existing["BookingState"] or 0) > 0:
                    return False, f"You are already in the reservation queue (position {existing['BookingState']})."
                if int(book["NumCanBorrow"] or 0) > 0:
                    return False, "This book is currently available. Please borrow it directly."
                loans = _one(cur, "SELECT COUNT(*) AS c FROM user_book WHERE BookId = ? AND BorrowState = 1",
                             (book_id,))["c"]
                if loans == 0:
                    return False, "No copies of this book are on loan, so there is nothing to reserve."
                queued = int(book["NumBookinged"] or 0)
                if queued >= loans:
                    return False, f"The reservation queue is full ({queued} of {loans} copies already reserved)."
                position = queued + 1
                cur.execute("UPDATE book SET NumBookinged = NumBookinged + 1 WHERE BookId = ?", (book_id,))
                if existing:
                    cur.execute("UPDATE user_book SET BookingState = ? WHERE StudentId = ? AND BookId = ?",
                                (position, student_id, book_id))
                else:
                    cur.execute(
                        "INSERT INTO user_book (StudentId, BookId, BorrowTime, ReturnTime, BorrowState, BookingState) "
                        "VALUES (?, ?, ?, NULL, 0, ?)",
                        (student_id, book_id, today, position),
                    )
            log_operation("RESERVE", actor, f"student={student_id} book={book_id} queue={position}")
            return True, (f"Reservation placed for '{book['BookName']}'. "
                          f"Your reservation queue number is {position}.")
        except Exception as exc:
            log_error("RESERVE", str(exc))
            return False, "Reservation failed due to a system error. No changes were made."

    def get_user_history(self, student_id):
        """Return {'borrowed': [...], 'returned': [...], 'reserved': [...]} for a user."""
        rows = db_manager.execute_query(
            "SELECT ub.StudentId, ub.BookId, ub.BorrowTime, ub.ReturnTime, ub.BorrowState, "
            "ub.BookingState, b.BookName FROM user_book ub LEFT JOIN book b ON b.BookId = ub.BookId "
            "WHERE ub.StudentId = ? ORDER BY ub.BorrowTime DESC",
            (str(student_id),),
        )
        result = {"borrowed": [], "returned": [], "reserved": []}
        for row in rows:
            row["BookName"] = row["BookName"] or "(unknown)"
            is_loan = int(row["BorrowState"] or 0) == 1
            row["Overdue"] = "Yes" if is_loan and is_overdue(row["BorrowTime"]) else "No"
            if int(row["BookingState"] or 0) > 0:
                result["reserved"].append(row)
            elif is_loan:
                result["borrowed"].append(row)
            else:
                result["returned"].append(row)
        return result

    def get_active_loans(self) -> list:
        """All current loans with borrower and book names (administrator view)."""
        rows = db_manager.execute_query(
            "SELECT ub.StudentId, u.Name, ub.BookId, b.BookName, ub.BorrowTime FROM user_book ub "
            "LEFT JOIN user u ON u.StudentId = ub.StudentId LEFT JOIN book b ON b.BookId = ub.BookId "
            "WHERE ub.BorrowState = 1 ORDER BY ub.BorrowTime"
        )
        for row in rows:
            row["Overdue"] = "Yes" if is_overdue(row["BorrowTime"]) else "No"
        return rows

    def get_reservation_queues(self) -> list:
        """All reservation queue entries ordered by book and queue position."""
        return db_manager.execute_query(
            "SELECT ub.BookId, b.BookName, ub.BookingState AS QueuePosition, ub.StudentId, u.Name "
            "FROM user_book ub LEFT JOIN book b ON b.BookId = ub.BookId "
            "LEFT JOIN user u ON u.StudentId = ub.StudentId "
            "WHERE ub.BookingState > 0 ORDER BY ub.BookId, ub.BookingState"
        )


borrow_service = BorrowService()
