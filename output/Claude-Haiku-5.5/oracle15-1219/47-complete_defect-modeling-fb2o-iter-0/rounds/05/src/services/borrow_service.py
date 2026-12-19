"""Circulation service: borrowing, returning and reservation queue management."""
from datetime import date, timedelta

from config.settings import LOAN_PERIOD_DAYS, MAX_BORROW_LIMIT
from models.user_book import UserBook
from services.errors import BusinessError
from utils.database import DatabaseError, db_manager, query_in, update_in
from utils.logger import log_error, log_operation
from utils.validators import validator


def _check_session(student_id):
    """Return an error message if the caller is not authenticated for this account, otherwise None.

    A logged-in user may only operate on their own account. Administrators may operate on
    behalf of any user (circulation management).
    """
    from services.auth_service import auth_service  # lazy import avoids a circular dependency

    current = auth_service.current_user
    if current is None:
        return "Please log in before performing circulation operations."
    if not current.is_administrator and current.student_id != student_id:
        return "You can only perform circulation operations on your own account."
    return None


def remove_reservation_in(conn, record_id, book_id):
    """Delete one reservation, decrement the book's reservation count and renumber the queue."""
    update_in(conn, "DELETE FROM user_book WHERE RecordId = ?", (record_id,))
    update_in(
        conn,
        "UPDATE book SET NumBookinged = CASE WHEN NumBookinged > 0 THEN NumBookinged - 1 ELSE 0 END, "
        "UpdateTime = CURRENT_TIMESTAMP WHERE BookId = ?",
        (book_id,),
    )
    pending = query_in(
        conn,
        "SELECT RecordId FROM user_book WHERE BookId = ? AND BorrowState = 0 AND BookingState > 0 "
        "ORDER BY BookingState, RecordId",
        (book_id,),
    )
    for position, row in enumerate(pending, start=1):
        update_in(conn, "UPDATE user_book SET BookingState = ? WHERE RecordId = ?", (position, row["RecordId"]))


def _ensure_user(conn, student_id):
    if not query_in(conn, "SELECT StudentId FROM user WHERE StudentId = ?", (student_id,)):
        raise BusinessError("User account not found.")


def _load_book(conn, book_id):
    rows = query_in(conn, "SELECT * FROM book WHERE BookId = ?", (book_id,))
    if not rows:
        raise BusinessError("Book not found. Please check the book ID.")
    return rows[0]


def _count_active_loans(conn, student_id):
    rows = query_in(conn, "SELECT COUNT(*) AS cnt FROM user_book WHERE StudentId = ? AND BorrowState = 1", (student_id,))
    return int(rows[0]["cnt"])


class BorrowService:
    """Implements borrow, return and reservation rules. Each state change runs in a transaction."""

    def borrow_book(self, student_id, book_id):
        ok, msg = validator.validate_student_id(student_id)
        if not ok:
            return False, msg
        ok, msg = validator.validate_book_id(book_id)
        if not ok:
            return False, msg
        sid = student_id.strip()
        bid = book_id.strip()
        session_error = _check_session(sid)
        if session_error:
            return False, session_error
        today = date.today()
        due = today + timedelta(days=LOAN_PERIOD_DAYS)
        title = ""
        try:
            with db_manager.transaction() as conn:
                _ensure_user(conn, sid)
                book = _load_book(conn, bid)
                title = book["BookName"]
                # Limit and duplicate rules are checked first so the user is told why a loan is refused.
                if _count_active_loans(conn, sid) >= MAX_BORROW_LIMIT:
                    raise BusinessError(
                        f"Borrowing limit reached: you may borrow at most {MAX_BORROW_LIMIT} books at a time. "
                        "Please return a book before borrowing another."
                    )
                if query_in(conn, "SELECT RecordId FROM user_book WHERE StudentId = ? AND BookId = ? AND BorrowState = 1", (sid, bid)):
                    raise BusinessError("Duplicate borrowing: you have already borrowed this book and have not returned it.")
                if int(book["NumCanBorrow"]) <= 0:
                    raise BusinessError(f"Insufficient stock: '{title}' has no available copies. You can reserve it instead.")

                update_in(
                    conn,
                    "INSERT INTO user_book (StudentId, BookId, BorrowTime, ReturnTime, BorrowState, BookingState) "
                    "VALUES (?, ?, ?, NULL, 1, 0)",
                    (sid, bid, today.isoformat()),
                )
                own_reservations = query_in(
                    conn,
                    "SELECT RecordId FROM user_book WHERE StudentId = ? AND BookId = ? AND BorrowState = 0 AND BookingState > 0",
                    (sid, bid),
                )
                for reservation in own_reservations:
                    remove_reservation_in(conn, reservation["RecordId"], bid)

                update_in(
                    conn,
                    "UPDATE book SET NumStorage = NumStorage - 1, NumCanBorrow = NumCanBorrow - 1, "
                    "UpdateTime = CURRENT_TIMESTAMP WHERE BookId = ?",
                    (bid,),
                )
        except (BusinessError, DatabaseError) as exc:
            return False, str(exc)

        log_operation("borrow", sid, f"book={bid} due={due.isoformat()}")
        return True, (
            f"Borrow successful! '{title}' (ID: {bid}) has been borrowed by {sid}. "
            f"Borrow date: {today.isoformat()}, due date: {due.isoformat()}."
        )

    def return_book(self, student_id, book_id):
        ok, msg = validator.validate_student_id(student_id)
        if not ok:
            return False, msg
        ok, msg = validator.validate_book_id(book_id)
        if not ok:
            return False, msg
        sid = student_id.strip()
        bid = book_id.strip()
        session_error = _check_session(sid)
        if session_error:
            return False, session_error
        today = date.today().isoformat()
        title = ""
        notified = False
        try:
            with db_manager.transaction() as conn:
                _ensure_user(conn, sid)
                title = _load_book(conn, bid)["BookName"]
                loans = query_in(
                    conn,
                    "SELECT RecordId, BorrowTime FROM user_book WHERE StudentId = ? AND BookId = ? AND BorrowState = 1 "
                    "ORDER BY RecordId LIMIT 1",
                    (sid, bid),
                )
                if not loans:
                    raise BusinessError("No active loan of this book was found under your account.")
                if today < str(loans[0]["BorrowTime"])[:10]:
                    raise BusinessError("Return date cannot be earlier than the borrow date.")

                update_in(
                    conn,
                    "UPDATE user_book SET BorrowState = 0, ReturnTime = ?, UpdateTime = CURRENT_TIMESTAMP WHERE RecordId = ?",
                    (today, loans[0]["RecordId"]),
                )
                update_in(
                    conn,
                    "UPDATE book SET NumStorage = NumStorage + 1, NumCanBorrow = NumCanBorrow + 1, "
                    "UpdateTime = CURRENT_TIMESTAMP WHERE BookId = ?",
                    (bid,),
                )
                next_reservation = query_in(
                    conn,
                    "SELECT RecordId, StudentId FROM user_book WHERE BookId = ? AND BorrowState = 0 AND BookingState > 0 "
                    "ORDER BY BookingState, RecordId LIMIT 1",
                    (bid,),
                )
                if next_reservation:
                    notified = True
                    log_operation("reservation_notice", next_reservation[0]["StudentId"],
                                  f"book {bid} is available for the next reservation")
                    remove_reservation_in(conn, next_reservation[0]["RecordId"], bid)
        except (BusinessError, DatabaseError) as exc:
            return False, str(exc)

        log_operation("return", sid, f"book={bid}")
        message = f"Return successful! '{title}' (ID: {bid}) was returned on {today}. Stock has been updated."
        if notified:
            message += " The next reader in the reservation queue has been notified."
        return True, message

    def reserve_book(self, student_id, book_id):
        ok, msg = validator.validate_student_id(student_id)
        if not ok:
            return False, msg
        ok, msg = validator.validate_book_id(book_id)
        if not ok:
            return False, msg
        sid = student_id.strip()
        bid = book_id.strip()
        session_error = _check_session(sid)
        if session_error:
            return False, session_error
        today = date.today().isoformat()
        title = ""
        queue_no = 0
        try:
            with db_manager.transaction() as conn:
                _ensure_user(conn, sid)
                book = _load_book(conn, bid)
                title = book["BookName"]
                if int(book["NumCanBorrow"]) > 0:
                    raise BusinessError("The book is currently available. Please borrow it instead of reserving it.")
                if query_in(
                    conn,
                    "SELECT RecordId FROM user_book WHERE StudentId = ? AND BookId = ? AND (BorrowState = 1 OR BookingState > 0)",
                    (sid, bid),
                ):
                    raise BusinessError("You already have an active loan or reservation for this book.")
                on_loan = int(query_in(
                    conn,
                    "SELECT COUNT(*) AS cnt FROM user_book WHERE BookId = ? AND BorrowState = 1",
                    (bid,),
                )[0]["cnt"])
                if on_loan == 0:
                    raise BusinessError("No copies of this book are in circulation, so it cannot be reserved.")
                queued = int(book["NumBookinged"])
                if queued >= on_loan:
                    raise BusinessError(f"The reservation queue is full ({queued} reservation(s) for {on_loan} copy/copies on loan).")

                queue_no = queued + 1
                update_in(
                    conn,
                    "INSERT INTO user_book (StudentId, BookId, BorrowTime, ReturnTime, BorrowState, BookingState) "
                    "VALUES (?, ?, ?, NULL, 0, ?)",
                    (sid, bid, today, queue_no),
                )
                update_in(
                    conn,
                    "UPDATE book SET NumBookinged = ?, UpdateTime = CURRENT_TIMESTAMP WHERE BookId = ?",
                    (queue_no, bid),
                )
        except (BusinessError, DatabaseError) as exc:
            return False, str(exc)

        log_operation("reserve", sid, f"book={bid} queue={queue_no}")
        return True, f"Reservation successful! You are number {queue_no} in the reservation queue for '{title}' (ID: {bid})."

    def cancel_reservation(self, student_id, book_id):
        ok, msg = validator.validate_student_id(student_id)
        if not ok:
            return False, msg
        ok, msg = validator.validate_book_id(book_id)
        if not ok:
            return False, msg
        sid = student_id.strip()
        bid = book_id.strip()
        session_error = _check_session(sid)
        if session_error:
            return False, session_error
        try:
            with db_manager.transaction() as conn:
                _ensure_user(conn, sid)
                rows = query_in(
                    conn,
                    "SELECT RecordId FROM user_book WHERE StudentId = ? AND BookId = ? AND BorrowState = 0 AND BookingState > 0",
                    (sid, bid),
                )
                if not rows:
                    raise BusinessError("No reservation was found for this book under your account.")
                remove_reservation_in(conn, rows[0]["RecordId"], bid)
        except (BusinessError, DatabaseError) as exc:
            return False, str(exc)
        log_operation("cancel_reservation", sid, f"book={bid}")
        return True, "Your reservation has been cancelled."

    def get_user_history(self, student_id):
        """Return current loans, returned records and reservations for a user, or None on failure."""
        sid = (student_id or "").strip()
        try:
            current = db_manager.execute_query(
                "SELECT ur.*, b.BookName AS BookName FROM user_book ur JOIN book b ON b.BookId = ur.BookId "
                "WHERE ur.StudentId = ? AND ur.BorrowState = 1 ORDER BY ur.BorrowTime, ur.RecordId",
                (sid,),
            )
            returned = db_manager.execute_query(
                "SELECT ur.*, b.BookName AS BookName FROM user_book ur JOIN book b ON b.BookId = ur.BookId "
                "WHERE ur.StudentId = ? AND ur.BorrowState = 0 AND ur.ReturnTime IS NOT NULL "
                "ORDER BY ur.ReturnTime DESC, ur.RecordId DESC",
                (sid,),
            )
            reservations = db_manager.execute_query(
                "SELECT ur.*, b.BookName AS BookName FROM user_book ur JOIN book b ON b.BookId = ur.BookId "
                "WHERE ur.StudentId = ? AND ur.BorrowState = 0 AND ur.BookingState > 0 ORDER BY ur.BookingState",
                (sid,),
            )
        except DatabaseError as exc:
            log_error("get_user_history", str(exc))
            return None
        return {
            "current": [UserBook.from_row(row) for row in current],
            "returned": [UserBook.from_row(row) for row in returned],
            "reservations": [UserBook.from_row(row) for row in reservations],
        }

    def get_active_loans(self):
        try:
            rows = db_manager.execute_query(
                "SELECT ur.*, b.BookName AS BookName, u.Name AS UserName FROM user_book ur "
                "JOIN book b ON b.BookId = ur.BookId JOIN user u ON u.StudentId = ur.StudentId "
                "WHERE ur.BorrowState = 1 ORDER BY ur.BorrowTime, ur.RecordId"
            )
        except DatabaseError as exc:
            log_error("get_active_loans", str(exc))
            return []
        return [UserBook.from_row(row) for row in rows]

    def get_reservation_queue(self):
        try:
            rows = db_manager.execute_query(
                "SELECT ur.*, b.BookName AS BookName, u.Name AS UserName FROM user_book ur "
                "JOIN book b ON b.BookId = ur.BookId JOIN user u ON u.StudentId = ur.StudentId "
                "WHERE ur.BorrowState = 0 AND ur.BookingState > 0 ORDER BY ur.BookId, ur.BookingState"
            )
        except DatabaseError as exc:
            log_error("get_reservation_queue", str(exc))
            return []
        return [UserBook.from_row(row) for row in rows]


borrow_service = BorrowService()
