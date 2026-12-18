"""Circulation services: borrowing, returning, reserving and loan queries."""
from datetime import date, timedelta

from config.settings import LOAN_PERIOD_DAYS, MAX_BORROW_LIMIT
from services.auth_service import auth_service
from services.book_service import book_service
from services.errors import BusinessRuleError
from utils.database import DB_ERRORS, db_manager
from utils.logger import log_operation
from utils.validators import normalize, validator

LOAN_SELECT = (
    "SELECT ub.RecordId, ub.StudentId, ub.BookId, b.BookName, ub.BorrowTime, "
    "ub.ReturnTime, ub.BorrowState, ub.BookingState "
    "FROM user_book ub JOIN book b ON b.BookId = ub.BookId "
)


def _parse_date(value):
    try:
        return date.fromisoformat(str(value)[:10])
    except ValueError:
        return None


def annotate_loan(row):
    """Add DueDate and Overdue fields to a loan row (in place) and return it."""
    borrowed = _parse_date(row.get("BorrowTime"))
    due = borrowed + timedelta(days=LOAN_PERIOD_DAYS) if borrowed else None
    row["DueDate"] = due.isoformat() if due else ""
    row["Overdue"] = bool(row.get("BorrowState")) and due is not None and date.today() > due
    return row


class BorrowService:
    """Borrow, return and reservation workflows with transactional integrity."""

    @staticmethod
    def _check_ids(student_id, book_id):
        # Authentication check: a session is required, and regular users may only act on their own account.
        if not auth_service.is_logged_in():
            return None, None, "Please log in before performing circulation operations."
        sid = normalize(student_id)
        bid = normalize(book_id)
        current = auth_service.current_user
        if not current.is_admin_user and sid != current.student_id:
            return None, None, "Regular users can only perform circulation operations on their own account."
        if not sid or not bid:
            return None, None, "Student ID and book ID are required."
        ok, msg = validator.validate_student_id(sid)
        if not ok:
            return None, None, msg
        ok, msg = validator.validate_book_id(bid)
        if not ok:
            return None, None, msg
        return sid, bid, ""

    @staticmethod
    def _fetch_book(conn, book_id):
        rows = db_manager.query_in(conn, "SELECT * FROM book WHERE BookId = ?", (book_id,))
        return rows[0] if rows else None

    @staticmethod
    def _fulfil_next_reservation(conn, book_id, today):
        """Assign a newly returned copy to the head of the reservation queue.

        Returns the student ID of the user who received the copy, or None.
        """
        queue = db_manager.query_in(
            conn,
            "SELECT RecordId, StudentId FROM user_book WHERE BookId = ? AND BorrowState = 0 "
            "AND BookingState > 0 ORDER BY BookingState, RecordId LIMIT 1",
            (book_id,),
        )
        if not queue:
            return None
        head = queue[0]
        db_manager.update_in(
            conn,
            "UPDATE user_book SET BorrowState = 1, BorrowTime = ?, ReturnTime = NULL, "
            "BookingState = 0, UpdateTime = CURRENT_TIMESTAMP WHERE RecordId = ?",
            (today, head["RecordId"]),
        )
        db_manager.update_in(
            conn,
            "UPDATE book SET NumStorage = NumStorage - 1, NumCanBorrow = NumCanBorrow - 1, "
            "NumBookinged = NumBookinged - 1, UpdateTime = CURRENT_TIMESTAMP WHERE BookId = ?",
            (book_id,),
        )
        db_manager.update_in(
            conn,
            "UPDATE user_book SET BookingState = BookingState - 1, UpdateTime = CURRENT_TIMESTAMP "
            "WHERE BookId = ? AND BorrowState = 0 AND BookingState > 0",
            (book_id,),
        )
        return head["StudentId"]

    def borrow_book(self, student_id, book_id):
        """Borrow a book. Returns (bool success, str message)."""
        sid, bid, err = self._check_ids(student_id, book_id)
        if err:
            return False, err
        try:
            with db_manager.transaction() as conn:
                if not db_manager.query_in(conn, "SELECT StudentId FROM user WHERE StudentId = ?", (sid,)):
                    raise BusinessRuleError("User not found.")
                book = self._fetch_book(conn, bid)
                if book is None:
                    raise BusinessRuleError(f"Book '{bid}' not found.")
                active = db_manager.scalar_in(
                    conn, "SELECT COUNT(*) AS c FROM user_book WHERE StudentId = ? AND BorrowState = 1", (sid,))
                if active >= MAX_BORROW_LIMIT:
                    raise BusinessRuleError(
                        f"Borrowing limit reached: you may hold at most {MAX_BORROW_LIMIT} books at a time.")
                if db_manager.scalar_in(
                        conn, "SELECT COUNT(*) AS c FROM user_book WHERE StudentId = ? AND BookId = ? "
                              "AND BorrowState = 1", (sid, bid)) > 0:
                    raise BusinessRuleError("You have already borrowed this book and not returned it.")
                if db_manager.scalar_in(
                        conn, "SELECT COUNT(*) AS c FROM user_book WHERE StudentId = ? AND BookId = ? "
                              "AND BorrowState = 0 AND BookingState > 0", (sid, bid)) > 0:
                    raise BusinessRuleError("You already hold a reservation for this book.")
                if book["NumCanBorrow"] <= 0 or book["NumStorage"] <= 0:
                    raise BusinessRuleError(
                        "Insufficient stock: no copies are available. You can reserve this book instead.")

                today = date.today().isoformat()
                db_manager.update_in(
                    conn,
                    "UPDATE book SET NumStorage = NumStorage - 1, NumCanBorrow = NumCanBorrow - 1, "
                    "UpdateTime = CURRENT_TIMESTAMP WHERE BookId = ?",
                    (bid,),
                )
                db_manager.update_in(
                    conn,
                    "INSERT INTO user_book (StudentId, BookId, BorrowTime, ReturnTime, BorrowState, BookingState) "
                    "VALUES (?, ?, ?, NULL, 1, 0)",
                    (sid, bid, today),
                )
                title = book["BookName"]
                remaining = book["NumCanBorrow"] - 1
        except BusinessRuleError as exc:
            return False, str(exc)
        except DB_ERRORS:
            return False, "The borrow could not be completed because of a database error."

        due = date.today() + timedelta(days=LOAN_PERIOD_DAYS)
        log_operation("BORROW", sid, f"book={bid}")
        return True, (f"Borrow successful: '{title}'. Due date: {due.isoformat()}. "
                      f"Remaining available copies: {remaining}.")

    def return_book(self, student_id, book_id):
        """Return a borrowed book. Returns (bool success, str message)."""
        sid, bid, err = self._check_ids(student_id, book_id)
        if err:
            return False, err
        try:
            with db_manager.transaction() as conn:
                loans = db_manager.query_in(
                    conn,
                    "SELECT RecordId FROM user_book WHERE StudentId = ? AND BookId = ? AND BorrowState = 1 "
                    "ORDER BY BorrowTime, RecordId LIMIT 1",
                    (sid, bid),
                )
                if not loans:
                    raise BusinessRuleError("No active loan found for this student and book.")
                book = self._fetch_book(conn, bid)
                if book is None:
                    raise BusinessRuleError("Book record not found.")
                today = date.today().isoformat()
                db_manager.update_in(
                    conn,
                    "UPDATE user_book SET BorrowState = 0, ReturnTime = ?, UpdateTime = CURRENT_TIMESTAMP "
                    "WHERE RecordId = ?",
                    (today, loans[0]["RecordId"]),
                )
                db_manager.update_in(
                    conn,
                    "UPDATE book SET NumStorage = NumStorage + 1, NumCanBorrow = NumCanBorrow + 1, "
                    "UpdateTime = CURRENT_TIMESTAMP WHERE BookId = ?",
                    (bid,),
                )
                next_user = self._fulfil_next_reservation(conn, bid, today)
                refreshed = self._fetch_book(conn, bid)
                available = refreshed["NumCanBorrow"]
                title = book["BookName"]
        except BusinessRuleError as exc:
            return False, str(exc)
        except DB_ERRORS:
            return False, "The return could not be completed because of a database error."

        message = f"Return successful: '{title}' returned. Available copies: {available}."
        if next_user:
            message += f" The returned copy was automatically assigned to reserved user {next_user}."
        log_operation("RETURN", sid, f"book={bid}")
        return True, message

    def reserve_book(self, student_id, book_id):
        """Join the reservation queue for a book that is out of stock.
        Returns (bool success, str message including the queue number)."""
        sid, bid, err = self._check_ids(student_id, book_id)
        if err:
            return False, err
        try:
            with db_manager.transaction() as conn:
                if not db_manager.query_in(conn, "SELECT StudentId FROM user WHERE StudentId = ?", (sid,)):
                    raise BusinessRuleError("User not found.")
                book = self._fetch_book(conn, bid)
                if book is None:
                    raise BusinessRuleError(f"Book '{bid}' not found.")
                if book["NumCanBorrow"] > 0:
                    raise BusinessRuleError(
                        "Copies are currently available. Please borrow the book directly instead of reserving it.")
                if db_manager.scalar_in(
                        conn, "SELECT COUNT(*) AS c FROM user_book WHERE StudentId = ? AND BookId = ? "
                              "AND BorrowState = 1", (sid, bid)) > 0:
                    raise BusinessRuleError("You currently have this book on loan.")
                existing = db_manager.query_in(
                    conn,
                    "SELECT BookingState FROM user_book WHERE StudentId = ? AND BookId = ? "
                    "AND BorrowState = 0 AND BookingState > 0",
                    (sid, bid),
                )
                if existing:
                    raise BusinessRuleError(
                        f"You already hold a reservation for this book (queue number {existing[0]['BookingState']}).")
                # Queue capacity is bounded by the number of copies currently out on loan.
                loans_out = db_manager.scalar_in(
                    conn, "SELECT COUNT(*) AS c FROM user_book WHERE BookId = ? AND BorrowState = 1", (bid,))
                if loans_out <= 0 or book["NumBookinged"] >= loans_out:
                    raise BusinessRuleError("The reservation queue for this book is full.")

                queue_no = book["NumBookinged"] + 1
                today = date.today().isoformat()
                db_manager.update_in(
                    conn,
                    "INSERT INTO user_book (StudentId, BookId, BorrowTime, ReturnTime, BorrowState, BookingState) "
                    "VALUES (?, ?, ?, NULL, 0, ?)",
                    (sid, bid, today, queue_no),
                )
                db_manager.update_in(
                    conn,
                    "UPDATE book SET NumBookinged = NumBookinged + 1, UpdateTime = CURRENT_TIMESTAMP "
                    "WHERE BookId = ?",
                    (bid,),
                )
                title = book["BookName"]
        except BusinessRuleError as exc:
            return False, str(exc)
        except DB_ERRORS:
            return False, "The reservation could not be completed because of a database error."

        log_operation("RESERVE", sid, f"book={bid} queue={queue_no}")
        return True, (f"Reservation successful for '{title}'. Your queue number is {queue_no}. "
                      f"You will be assigned a copy automatically when one is returned.")

    def cancel_reservation(self, student_id, book_id):
        """Cancel a pending reservation and close the gap in the queue."""
        sid, bid, err = self._check_ids(student_id, book_id)
        if err:
            return False, err
        try:
            with db_manager.transaction() as conn:
                rows = db_manager.query_in(
                    conn,
                    "SELECT RecordId, BookingState FROM user_book WHERE StudentId = ? AND BookId = ? "
                    "AND BorrowState = 0 AND BookingState > 0",
                    (sid, bid),
                )
                if not rows:
                    raise BusinessRuleError("You have no pending reservation for this book.")
                position = rows[0]["BookingState"]
                db_manager.update_in(conn, "DELETE FROM user_book WHERE RecordId = ?", (rows[0]["RecordId"],))
                db_manager.update_in(
                    conn,
                    "UPDATE user_book SET BookingState = BookingState - 1, UpdateTime = CURRENT_TIMESTAMP "
                    "WHERE BookId = ? AND BorrowState = 0 AND BookingState > ?",
                    (bid, position),
                )
                db_manager.update_in(
                    conn,
                    "UPDATE book SET NumBookinged = NumBookinged - 1, UpdateTime = CURRENT_TIMESTAMP "
                    "WHERE BookId = ?",
                    (bid,),
                )
        except BusinessRuleError as exc:
            return False, str(exc)
        except DB_ERRORS:
            return False, "Cancellation failed because of a database error."
        log_operation("CANCEL_RESERVATION", sid, f"book={bid}")
        return True, f"Reservation for book '{bid}' has been cancelled."

    def get_user_history(self, student_id):
        """Return {'current': [...], 'past': [...], 'reservations': [...]} for a user."""
        sid = normalize(student_id)
        current = [annotate_loan(r) for r in db_manager.execute_query(
            LOAN_SELECT + "WHERE ub.StudentId = ? AND ub.BorrowState = 1 ORDER BY ub.BorrowTime", (sid,))]
        past = db_manager.execute_query(
            LOAN_SELECT + "WHERE ub.StudentId = ? AND ub.BorrowState = 0 AND ub.BookingState = 0 "
                          "AND ub.ReturnTime IS NOT NULL ORDER BY ub.ReturnTime DESC", (sid,))
        reservations = db_manager.execute_query(
            LOAN_SELECT + "WHERE ub.StudentId = ? AND ub.BorrowState = 0 AND ub.BookingState > 0 "
                          "ORDER BY ub.BookingState", (sid,))
        return {"current": current, "past": past, "reservations": reservations}

    def get_all_loans(self, overdue_only=False):
        """All active loans, annotated with due date and overdue flag."""
        rows = [annotate_loan(r) for r in db_manager.execute_query(
            LOAN_SELECT + "WHERE ub.BorrowState = 1 ORDER BY ub.BorrowTime")]
        if overdue_only:
            rows = [r for r in rows if r["Overdue"]]
        return rows

    def get_all_reservations(self):
        return db_manager.execute_query(
            LOAN_SELECT + "WHERE ub.BorrowState = 0 AND ub.BookingState > 0 ORDER BY ub.BookId, ub.BookingState")

    def get_book_status(self, book_id):
        """Detailed book information with its circulation status, or None if not found."""
        bid = normalize(book_id)
        book = book_service.get_book_by_id(bid)
        if book is None:
            return None
        loans = [annotate_loan(r) for r in db_manager.execute_query(
            LOAN_SELECT + "WHERE ub.BookId = ? AND ub.BorrowState = 1 ORDER BY ub.BorrowTime", (bid,))]
        reservations = db_manager.execute_query(
            LOAN_SELECT + "WHERE ub.BookId = ? AND ub.BorrowState = 0 AND ub.BookingState > 0 "
                          "ORDER BY ub.BookingState", (bid,))
        return {"book": book, "loans": loans, "reservations": reservations}


borrow_service = BorrowService()
