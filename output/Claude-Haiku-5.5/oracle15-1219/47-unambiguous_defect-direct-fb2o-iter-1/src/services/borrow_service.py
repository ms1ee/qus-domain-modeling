"""Circulation service: borrowing, returning, reserving and personal records."""
from datetime import date, datetime, timedelta

from config.settings import BORROW_LIMITS, LOAN_PERIOD_DAYS
from services.auth_service import auth_service
from services.book_service import process_reservation_queue
from utils.database import (
    DatabaseError,
    TransactionAbort,
    compact_reservation_queue,
    count_active_loans,
    db_manager,
    query_on,
    update_on,
)
from utils.logger import log_operation
from utils.validators import validator

INSUFFICIENT_STOCK_MESSAGE = ("Insufficient stock: no copies are available for borrowing "
                              "(insufficient stock). You can reserve the book instead.")


def _parse_date(text):
    try:
        return datetime.strptime(str(text)[:10], "%Y-%m-%d").date()
    except (TypeError, ValueError):
        return None


def _copies_available(conn, book_id, num_storage, num_can_borrow):
    """Real number of copies that can be lent out: the cached counter must agree with
    stock minus copies actually on loan, so the lower of the two is used."""
    on_loan_rows = query_on(
        conn, "SELECT COUNT(*) AS c FROM user_book WHERE BookId = ? AND BorrowState = 1", (book_id,))
    on_loan = int(on_loan_rows[0]["c"]) if on_loan_rows else 0
    return min(int(num_can_borrow or 0), int(num_storage or 0) - on_loan)


class BorrowService:
    # ----- identity and validation helpers --------------------------------
    @staticmethod
    def _require_login():
        if auth_service.current_user is None:
            return False, "Identity verification required: please log in before borrowing or returning books."
        return True, ""

    @staticmethod
    def _check_ownership(student_id):
        """A regular user may only act on their own account; administrators may act on any account."""
        current = auth_service.current_user
        if current is not None and not current["IsAdmin"] and current["StudentId"] != student_id:
            return False, "Access denied: you can only manage your own borrowing records."
        return True, ""

    @staticmethod
    def _clean_ids(student_id, book_id):
        sid = str(student_id or "").strip()
        bid = str(book_id or "").strip()
        ok, msg = validator.validate_student_id(sid)
        if not ok:
            return None, None, msg
        ok, msg = validator.validate_book_id(bid)
        if not ok:
            return None, None, msg
        return sid, bid, ""

    @staticmethod
    def _find_record(conn, sid, bid):
        rows = query_on(conn, "SELECT BorrowState, BookingState FROM user_book "
                              "WHERE StudentId = ? AND BookId = ?", (sid, bid))
        return rows[0] if rows else None

    # ----- circulation operations ----------------------------------------
    def borrow_book(self, student_id, book_id):
        """Borrow one copy. Returns (bool success, str message)."""
        sid, bid, msg = self._clean_ids(student_id, book_id)
        if sid is None:
            return False, msg
        today = date.today().isoformat()
        try:
            with db_manager.transaction() as conn:
                book = query_on(conn, "SELECT BookName, NumStorage, NumCanBorrow FROM book WHERE BookId = ?",
                                (bid,))
                if not book:
                    raise TransactionAbort("Book not found. Please check the book ID.")
                available = _copies_available(conn, bid, book[0]["NumStorage"], book[0]["NumCanBorrow"])
                if available <= 0:
                    raise TransactionAbort(INSUFFICIENT_STOCK_MESSAGE)
                ok, msg = self._require_login()
                if not ok:
                    raise TransactionAbort(msg)
                user = query_on(conn, "SELECT StudentId, IsAdmin FROM user WHERE StudentId = ?", (sid,))
                if not user:
                    raise TransactionAbort("Identity verification failed: this student ID is not registered.")
                ok, msg = self._check_ownership(sid)
                if not ok:
                    raise TransactionAbort(msg)
                existing = self._find_record(conn, sid, bid)
                if existing and existing["BorrowState"] == 1:
                    raise TransactionAbort("Duplicate loan: you have already borrowed this book. "
                                           "Return it before borrowing again.")
                limit = BORROW_LIMITS["admin" if user[0]["IsAdmin"] else "user"]
                if count_active_loans(conn, sid) >= limit:
                    raise TransactionAbort(f"Borrowing limit reached: you may hold at most {limit} book(s).")
                if existing:
                    update_on(
                        conn,
                        "UPDATE user_book SET BorrowState = 1, BookingState = 0, BorrowTime = ?, "
                        "ReturnTime = NULL, UpdateTime = CURRENT_TIMESTAMP WHERE StudentId = ? AND BookId = ?",
                        (today, sid, bid),
                    )
                else:
                    update_on(
                        conn,
                        "INSERT INTO user_book (StudentId, BookId, BorrowTime, ReturnTime, BorrowState, BookingState) "
                        "VALUES (?, ?, ?, NULL, 1, 0)",
                        (sid, bid, today),
                    )
                update_on(conn, "UPDATE book SET NumCanBorrow = ? - 1, "
                                "UpdateTime = CURRENT_TIMESTAMP WHERE BookId = ?",
                          (available, bid))
                if existing and existing["BookingState"] > 0:
                    compact_reservation_queue(conn, bid)
                title = book[0]["BookName"]
                left = available - 1
        except TransactionAbort as exc:
            return False, str(exc)
        except DatabaseError:
            return False, "Borrowing failed because of a database error."
        due = date.today() + timedelta(days=LOAN_PERIOD_DAYS)
        log_operation("borrow", sid, f"book_id={bid}")
        return True, (f"Borrow successful! '{title}' (ID: {bid}) is due on {due.isoformat()}. "
                      f"Copies left in stock: {left}.")

    def return_book(self, student_id, book_id):
        """Return a borrowed copy; a queued reservation is served automatically. Returns (bool, msg)."""
        sid, bid, msg = self._clean_ids(student_id, book_id)
        if sid is None:
            return False, msg
        ok, msg = self._require_login()
        if not ok:
            return False, msg
        ok, msg = self._check_ownership(sid)
        if not ok:
            return False, msg
        today = date.today().isoformat()
        try:
            with db_manager.transaction() as conn:
                record = self._find_record(conn, sid, bid)
                if not record or record["BorrowState"] != 1:
                    raise TransactionAbort("No active loan of this book was found for this student.")
                update_on(conn, "UPDATE user_book SET BorrowState = 0, ReturnTime = ?, "
                                "UpdateTime = CURRENT_TIMESTAMP WHERE StudentId = ? AND BookId = ?",
                          (today, sid, bid))
                update_on(conn, "UPDATE book SET NumCanBorrow = NumCanBorrow + 1, "
                                "UpdateTime = CURRENT_TIMESTAMP WHERE BookId = ?", (bid,))
                fulfilled = process_reservation_queue(conn, bid, today)
                title = query_on(conn, "SELECT BookName FROM book WHERE BookId = ?", (bid,))[0]["BookName"]
        except TransactionAbort as exc:
            return False, str(exc)
        except DatabaseError:
            return False, "Return failed because of a database error."
        message = f"Return successful. '{title}' (ID: {bid}) has been returned on {today}."
        if fulfilled:
            message += f" The next reservation (student {', '.join(fulfilled)}) was assigned automatically."
        log_operation("return", sid, f"book_id={bid}")
        return True, message

    def reserve_book(self, student_id, book_id):
        """Join the reservation queue for an out-of-stock book. Returns (bool, msg)."""
        sid, bid, msg = self._clean_ids(student_id, book_id)
        if sid is None:
            return False, msg
        ok, msg = self._require_login()
        if not ok:
            return False, msg
        ok, msg = self._check_ownership(sid)
        if not ok:
            return False, msg
        today = date.today().isoformat()
        try:
            with db_manager.transaction() as conn:
                if not query_on(conn, "SELECT 1 FROM user WHERE StudentId = ?", (sid,)):
                    raise TransactionAbort("Identity verification failed: this student ID is not registered.")
                book = query_on(conn, "SELECT BookName, NumStorage, NumCanBorrow, NumBookinged "
                                      "FROM book WHERE BookId = ?", (bid,))
                if not book:
                    raise TransactionAbort("Book not found. Please check the book ID.")
                info = book[0]
                if _copies_available(conn, bid, info["NumStorage"], info["NumCanBorrow"]) > 0:
                    raise TransactionAbort("Copies are currently available. Please borrow the book directly.")
                existing = self._find_record(conn, sid, bid)
                if existing and existing["BorrowState"] == 1:
                    raise TransactionAbort("You are currently borrowing this book.")
                if existing and existing["BookingState"] > 0:
                    raise TransactionAbort(
                        f"You are already in the reservation queue (position {existing['BookingState']}).")
                if info["NumBookinged"] >= info["NumStorage"]:
                    raise TransactionAbort("The reservation queue is full "
                                           "(reservations cannot exceed the stock quantity).")
                max_row = query_on(conn, "SELECT COALESCE(MAX(BookingState), 0) AS m FROM user_book "
                                         "WHERE BookId = ?", (bid,))
                position = int(max_row[0]["m"]) + 1
                if existing:
                    update_on(conn, "UPDATE user_book SET BorrowState = 0, BookingState = ?, BorrowTime = ?, "
                                    "ReturnTime = NULL, UpdateTime = CURRENT_TIMESTAMP "
                                    "WHERE StudentId = ? AND BookId = ?",
                              (position, today, sid, bid))
                else:
                    update_on(conn, "INSERT INTO user_book (StudentId, BookId, BorrowTime, ReturnTime, "
                                    "BorrowState, BookingState) VALUES (?, ?, ?, NULL, 0, ?)",
                              (sid, bid, today, position))
                update_on(conn, "UPDATE book SET NumBookinged = NumBookinged + 1, "
                                "UpdateTime = CURRENT_TIMESTAMP WHERE BookId = ?", (bid,))
                title = info["BookName"]
        except TransactionAbort as exc:
            return False, str(exc)
        except DatabaseError:
            return False, "Reservation failed because of a database error."
        log_operation("reserve", sid, f"book_id={bid} queue_no={position}")
        return True, f"Reservation successful! You are number {position} in the queue for '{title}'."

    def cancel_reservation(self, student_id, book_id):
        """Leave the reservation queue. Returns (bool, msg)."""
        sid, bid, msg = self._clean_ids(student_id, book_id)
        if sid is None:
            return False, msg
        ok, msg = self._require_login()
        if not ok:
            return False, msg
        ok, msg = self._check_ownership(sid)
        if not ok:
            return False, msg
        try:
            with db_manager.transaction() as conn:
                record = self._find_record(conn, sid, bid)
                if not record or record["BookingState"] <= 0 or record["BorrowState"] == 1:
                    raise TransactionAbort("No reservation was found for this book.")
                update_on(conn, "DELETE FROM user_book WHERE StudentId = ? AND BookId = ?", (sid, bid))
                compact_reservation_queue(conn, bid)
        except TransactionAbort as exc:
            return False, str(exc)
        except DatabaseError:
            return False, "Cancellation failed because of a database error."
        log_operation("cancel_reservation", sid, f"book_id={bid}")
        return True, "Reservation cancelled."

    # ----- queries -------------------------------------------------------
    def get_user_loans(self, student_id):
        try:
            return db_manager.execute_query(
                "SELECT ub.BookId, b.BookName, ub.BorrowTime FROM user_book ub "
                "JOIN book b ON b.BookId = ub.BookId "
                "WHERE ub.StudentId = ? AND ub.BorrowState = 1 ORDER BY ub.BorrowTime",
                (str(student_id or "").strip(),))
        except DatabaseError:
            return []

    def get_user_history(self, student_id):
        try:
            return db_manager.execute_query(
                "SELECT ub.BookId, b.BookName, ub.BorrowTime, ub.ReturnTime FROM user_book ub "
                "JOIN book b ON b.BookId = ub.BookId "
                "WHERE ub.StudentId = ? AND ub.BorrowState = 0 AND ub.BookingState = 0 "
                "AND ub.ReturnTime IS NOT NULL ORDER BY ub.ReturnTime DESC",
                (str(student_id or "").strip(),))
        except DatabaseError:
            return []

    def get_user_reservations(self, student_id):
        try:
            return db_manager.execute_query(
                "SELECT ub.BookingState AS QueueNo, ub.BookId, b.BookName FROM user_book ub "
                "JOIN book b ON b.BookId = ub.BookId "
                "WHERE ub.StudentId = ? AND ub.BookingState > 0 ORDER BY ub.BookingState",
                (str(student_id or "").strip(),))
        except DatabaseError:
            return []

    def get_all_active_loans(self):
        try:
            return db_manager.execute_query(
                "SELECT ub.StudentId, u.Name, ub.BookId, b.BookName, ub.BorrowTime FROM user_book ub "
                "JOIN user u ON u.StudentId = ub.StudentId JOIN book b ON b.BookId = ub.BookId "
                "WHERE ub.BorrowState = 1 ORDER BY ub.BorrowTime")
        except DatabaseError:
            return []

    def get_reservation_queue(self, book_id):
        try:
            return db_manager.execute_query(
                "SELECT ub.BookingState AS QueueNo, ub.StudentId, u.Name FROM user_book ub "
                "JOIN user u ON u.StudentId = ub.StudentId "
                "WHERE ub.BookId = ? AND ub.BookingState > 0 ORDER BY ub.BookingState",
                (str(book_id or "").strip(),))
        except DatabaseError:
            return []

    def get_due_date(self, borrow_time):
        """Due date (YYYY-MM-DD) for a loan started on borrow_time, or '-' if unknown."""
        start = _parse_date(borrow_time)
        if start is None:
            return "-"
        return (start + timedelta(days=LOAN_PERIOD_DAYS)).isoformat()

    def is_overdue(self, borrow_time, borrow_state):
        """A loan is overdue once the loan period has expired while still borrowed."""
        if int(borrow_state or 0) != 1:
            return False
        start = _parse_date(borrow_time)
        return start is not None and date.today() > start + timedelta(days=LOAN_PERIOD_DAYS)


borrow_service = BorrowService()
