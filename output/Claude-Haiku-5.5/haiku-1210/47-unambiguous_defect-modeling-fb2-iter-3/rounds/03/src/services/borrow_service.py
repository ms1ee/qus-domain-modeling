"""Circulation service: borrowing, returning and reserving books."""
from models.borrow_record import BorrowRecord
from services.auth_service import auth_service
from services.circulation_utils import (
    borrow_limit_for,
    count_active_loans,
    count_book_loans,
    due_date_of,
    get_book_row,
    get_user_row,
    is_overdue,
    parse_date,
    release_reservation,
    today_str,
)
from utils.database import DatabaseError, TransactionAbort, db_manager, fetch_one, fetch_all
from utils.logger import log_error, log_operation, log_system_event
from utils.validators import validator


class BorrowService:
    """Implements borrow, return and reservation workflows with transactions."""

    def _normalize_ids(self, student_id, book_id):
        sid = "" if student_id is None else str(student_id).strip()
        bid = "" if book_id is None else str(book_id).strip()
        ok, err = validator.validate_student_id(sid)
        if not ok:
            return None, None, err
        ok, err = validator.validate_book_id(bid)
        if not ok:
            return None, None, err
        return sid, bid, ""

    def _check_identity(self, sid):
        """Verify that a reader is logged in and acting on their own account (admins excepted)."""
        current = auth_service.current_user
        if current is None:
            return "Borrow denied: please log in before borrowing."
        if not current.is_admin and current.studentId != sid:
            return "Borrow denied: you can only borrow books for your own account."
        return ""

    def borrow_book(self, student_id, book_id):
        sid, bid, err = self._normalize_ids(student_id, book_id)
        if err:
            return False, err
        identity_error = self._check_identity(sid)
        if identity_error:
            return False, identity_error
        today = today_str()
        try:
            with db_manager.transaction() as conn:
                user = get_user_row(conn, sid)
                if user is None:
                    raise TransactionAbort(
                        "Borrow denied: identity could not be verified (student ID not registered)."
                    )
                book = get_book_row(conn, bid)
                if book is None:
                    raise TransactionAbort(f"Book {bid} does not exist.")
                is_admin = int(user["IsAdmin"] or 0) == 1
                existing = fetch_one(
                    conn,
                    "SELECT * FROM user_book WHERE StudentId = ? AND BookId = ?",
                    (sid, bid),
                )
                if existing is not None and int(existing["BorrowState"] or 0) == 1:
                    raise TransactionAbort(
                        f"Duplicate borrow: you already have '{book['BookName']}' on loan."
                    )
                limit = borrow_limit_for(is_admin)
                if count_active_loans(conn, sid) >= limit:
                    raise TransactionAbort(
                        f"Borrowing limit reached: at most {limit} books for this account type."
                    )
                can_borrow = int(book["NumCanBorrow"])
                booked = int(book["NumBookinged"])
                queue_position = int(existing["BookingState"] or 0) if existing is not None else 0
                if can_borrow <= 0:
                    raise TransactionAbort(
                        f"Insufficient stock: '{book['BookName']}' has no copies available. "
                        "You can reserve it instead."
                    )
                if queue_position == 0 and can_borrow <= booked:
                    raise TransactionAbort(
                        "All available copies are held for readers in the reservation queue. "
                        "Please reserve the book instead."
                    )
                cur = conn.execute(
                    "UPDATE book SET NumStorage = NumStorage - 1, NumCanBorrow = NumCanBorrow - 1, "
                    "UpdateTime = CURRENT_TIMESTAMP WHERE BookId = ? AND NumCanBorrow > 0",
                    (bid,),
                )
                if cur.rowcount != 1:
                    raise TransactionAbort("Insufficient stock: the last copy was just taken.")
                if queue_position > 0:
                    release_reservation(conn, sid, bid)
                if existing is not None:
                    conn.execute(
                        "UPDATE user_book SET BorrowTime = ?, ReturnTime = NULL, BorrowState = 1, "
                        "BookingState = 0, UpdateTime = CURRENT_TIMESTAMP "
                        "WHERE StudentId = ? AND BookId = ?",
                        (today, sid, bid),
                    )
                else:
                    conn.execute(
                        "INSERT INTO user_book (StudentId, BookId, BorrowTime, ReturnTime, "
                        "BorrowState, BookingState) VALUES (?, ?, ?, NULL, 1, 0)",
                        (sid, bid, today),
                    )
                updated = get_book_row(conn, bid)
                title = book["BookName"]
                remaining = int(updated["NumCanBorrow"])
        except TransactionAbort as exc:
            return False, str(exc)
        except DatabaseError:
            return False, "Borrowing failed due to a database error. Please try again."
        due = due_date_of(today)
        log_operation("BORROW", sid, f"book={bid} borrow_time={today} due={due}")
        return True, (
            f"Borrow successful! '{title}' borrowed on {today}, due {due}. "
            f"Remaining copies: {remaining}."
        )

    def return_book(self, student_id, book_id):
        sid, bid, err = self._normalize_ids(student_id, book_id)
        if err:
            return False, err
        today = today_str()
        try:
            with db_manager.transaction() as conn:
                record = fetch_one(
                    conn,
                    "SELECT * FROM user_book WHERE StudentId = ? AND BookId = ? AND BorrowState = 1",
                    (sid, bid),
                )
                if record is None:
                    raise TransactionAbort("No active loan found for this student and book.")
                book = get_book_row(conn, bid)
                overdue = is_overdue(record["BorrowTime"], parse_date(today))
                conn.execute(
                    "UPDATE user_book SET BorrowState = 0, ReturnTime = ?, "
                    "UpdateTime = CURRENT_TIMESTAMP WHERE StudentId = ? AND BookId = ?",
                    (today, sid, bid),
                )
                conn.execute(
                    "UPDATE book SET NumStorage = NumStorage + 1, NumCanBorrow = NumCanBorrow + 1, "
                    "UpdateTime = CURRENT_TIMESTAMP WHERE BookId = ?",
                    (bid,),
                )
                next_reader = fetch_one(
                    conn,
                    "SELECT StudentId FROM user_book WHERE BookId = ? AND BookingState > 0 "
                    "ORDER BY BookingState LIMIT 1",
                    (bid,),
                )
                title = book["BookName"] if book else bid
        except TransactionAbort as exc:
            return False, str(exc)
        except DatabaseError:
            return False, "Return failed due to a database error. Please try again."
        messages = [f"Return successful! '{title}' returned on {today}."]
        if overdue:
            messages.append("Note: this book was returned after the loan period (overdue).")
        if next_reader is not None:
            reader = next_reader["StudentId"]
            messages.append(
                f"Reservation notice: reader {reader} is first in the queue and can borrow it now."
            )
            log_system_event("RESERVATION_NOTICE", f"book={bid} next_reader={reader}")
        log_operation("RETURN", sid, f"book={bid} return_time={today} overdue={overdue}")
        return True, " ".join(messages)

    def reserve_book(self, student_id, book_id):
        sid, bid, err = self._normalize_ids(student_id, book_id)
        if err:
            return False, err
        position = 0
        title = bid
        try:
            with db_manager.transaction() as conn:
                user = get_user_row(conn, sid)
                if user is None:
                    raise TransactionAbort("Reservation denied: student ID is not registered.")
                book = get_book_row(conn, bid)
                if book is None:
                    raise TransactionAbort(f"Book {bid} does not exist.")
                title = book["BookName"]
                existing = fetch_one(
                    conn,
                    "SELECT * FROM user_book WHERE StudentId = ? AND BookId = ?",
                    (sid, bid),
                )
                if existing is not None and int(existing["BorrowState"] or 0) == 1:
                    raise TransactionAbort("You already have this book on loan.")
                if existing is not None and int(existing["BookingState"] or 0) > 0:
                    raise TransactionAbort(
                        f"You are already in the reservation queue (position {existing['BookingState']})."
                    )
                can_borrow = int(book["NumCanBorrow"])
                booked = int(book["NumBookinged"])
                if can_borrow > booked:
                    raise TransactionAbort(
                        "Copies are available now. Please borrow the book instead of reserving it."
                    )
                on_loan = count_book_loans(conn, bid)
                if on_loan == 0:
                    raise TransactionAbort(
                        "No copies of this book are on loan, so a reservation cannot be queued."
                    )
                if booked >= on_loan:
                    raise TransactionAbort("The reservation queue for this book is full.")
                row = fetch_one(
                    conn,
                    "SELECT COALESCE(MAX(BookingState), 0) + 1 AS pos FROM user_book "
                    "WHERE BookId = ? AND BookingState > 0",
                    (bid,),
                )
                position = int(row["pos"])
                if existing is not None:
                    conn.execute(
                        "UPDATE user_book SET BookingState = ?, UpdateTime = CURRENT_TIMESTAMP "
                        "WHERE StudentId = ? AND BookId = ?",
                        (position, sid, bid),
                    )
                else:
                    conn.execute(
                        "INSERT INTO user_book (StudentId, BookId, BorrowTime, ReturnTime, "
                        "BorrowState, BookingState) VALUES (?, ?, ?, NULL, 0, ?)",
                        (sid, bid, today_str(), position),
                    )
                conn.execute(
                    "UPDATE book SET NumBookinged = NumBookinged + 1, "
                    "UpdateTime = CURRENT_TIMESTAMP WHERE BookId = ?",
                    (bid,),
                )
        except TransactionAbort as exc:
            return False, str(exc)
        except DatabaseError:
            return False, "Reservation failed due to a database error. Please try again."
        log_operation("RESERVE", sid, f"book={bid} queue_number={position}")
        return True, f"Reservation successful! '{title}' - your queue number is {position}."

    def get_user_history(self, student_id):
        """Return {'borrowed': [...], 'reserved': [...], 'returned': [...]} or None on error."""
        sid = "" if student_id is None else str(student_id).strip()
        try:
            rows = db_manager.execute_query(
                "SELECT ub.*, b.BookName AS BookName, b.Auth AS Auth FROM user_book ub "
                "JOIN book b ON b.BookId = ub.BookId WHERE ub.StudentId = ? "
                "ORDER BY ub.BorrowTime DESC, ub.BookId",
                (sid,),
            )
        except DatabaseError:
            return None
        records = [BorrowRecord.from_row(r) for r in rows]
        return {
            "borrowed": [r for r in records if r.borrowState],
            "reserved": [r for r in records if not r.borrowState and r.bookingState > 0],
            "returned": [r for r in records if not r.borrowState and r.bookingState == 0],
        }

    def get_book_circulation(self, book_id):
        """Return current loans, reservation queue and returned-record count for a book."""
        bid = "" if book_id is None else str(book_id).strip()
        try:
            loans = db_manager.execute_query(
                "SELECT ub.StudentId, u.Name, ub.BorrowTime FROM user_book ub "
                "JOIN user u ON u.StudentId = ub.StudentId "
                "WHERE ub.BookId = ? AND ub.BorrowState = 1 ORDER BY ub.BorrowTime",
                (bid,),
            )
            reservations = db_manager.execute_query(
                "SELECT ub.StudentId, u.Name, ub.BookingState FROM user_book ub "
                "JOIN user u ON u.StudentId = ub.StudentId "
                "WHERE ub.BookId = ? AND ub.BookingState > 0 ORDER BY ub.BookingState",
                (bid,),
            )
            history = db_manager.execute_query(
                "SELECT COUNT(*) AS n FROM user_book WHERE BookId = ? "
                "AND BorrowState = 0 AND BookingState = 0",
                (bid,),
            )
        except DatabaseError:
            return None
        return {
            "loans": loans,
            "reservations": reservations,
            "returned_records": int(history[0]["n"]) if history else 0,
        }

    def get_all_active_loans(self):
        try:
            return db_manager.execute_query(
                "SELECT ub.StudentId, ub.BookId, ub.BorrowTime, b.BookName FROM user_book ub "
                "JOIN book b ON b.BookId = ub.BookId WHERE ub.BorrowState = 1 "
                "ORDER BY ub.BorrowTime, ub.StudentId"
            )
        except DatabaseError:
            return []

    def get_all_reservations(self):
        try:
            return db_manager.execute_query(
                "SELECT ub.StudentId, ub.BookId, ub.BookingState, b.BookName FROM user_book ub "
                "JOIN book b ON b.BookId = ub.BookId WHERE ub.BookingState > 0 "
                "ORDER BY ub.BookId, ub.BookingState"
            )
        except DatabaseError:
            return []


borrow_service = BorrowService()
