"""Circulation service: borrowing, returning, reserving and history queries."""
from datetime import date, timedelta

from config.settings import (
    LOAN_PERIOD_DAYS,
    MAX_BORROW_ADMIN,
    MAX_BORROW_REGULAR,
    MAX_COPIES_PER_BOOK,
)
from utils.database import DatabaseError, db_manager
from utils.logger import log_operation
from utils.validators import clean_text, first_error, validator


def _fetch_one(conn, sql, params=()):
    row = conn.execute(sql, params).fetchone()
    return dict(row) if row is not None else None


def _today_str():
    return date.today().isoformat()


def _enrich(row):
    """Add DueDate, Overdue and Status fields to an active loan row."""
    due = date.fromisoformat(row["BorrowTime"]) + timedelta(days=LOAN_PERIOD_DAYS)
    row["DueDate"] = due.isoformat()
    row["Overdue"] = date.today() > due
    row["Status"] = "OVERDUE" if row["Overdue"] else "ON LOAN"
    return row


class BorrowService:
    """Business rules for borrowing, returning and reserving books.

    Stock model: NumStorage is the number of copies currently on the shelf and
    NumCanBorrow the number available to lend. Borrowing decreases both by 1,
    returning increases both by 1. Total copies = NumStorage + active loans.
    """

    @staticmethod
    def _limit_for(user):
        return MAX_BORROW_ADMIN if int(user.get("IsAdmin") or 0) == 1 else MAX_BORROW_REGULAR

    def borrow_book(self, student_id, book_id):
        """Borrow one copy of a book. Returns (bool success, str message)."""
        sid = clean_text(student_id)
        bid = clean_text(book_id)
        error = first_error(validator.validate_student_id(sid), validator.validate_book_id(bid))
        if error:
            return False, error
        try:
            with db_manager.transaction() as conn:
                user = _fetch_one(conn, "SELECT StudentId, IsAdmin FROM user WHERE StudentId = ?", (sid,))
                if user is None:
                    return False, f"Student ID '{sid}' is not registered."
                book = _fetch_one(conn, "SELECT * FROM book WHERE BookId = ?", (bid,))
                if book is None:
                    return False, f"No book found with ID '{bid}'."
                title = book["BookName"]
                same = _fetch_one(
                    conn,
                    "SELECT COUNT(*) AS c FROM user_book WHERE StudentId = ? AND BookId = ? AND BorrowState = 1",
                    (sid, bid),
                )["c"]
                if same >= MAX_COPIES_PER_BOOK:
                    return False, (
                        f"'{title}' is already borrowed by you ({same} copies, the maximum allowed). "
                        "Return a copy before borrowing again."
                    )
                total = _fetch_one(
                    conn,
                    "SELECT COUNT(*) AS c FROM user_book WHERE StudentId = ? AND BorrowState = 1",
                    (sid,),
                )["c"]
                limit = self._limit_for(user)
                if total >= limit:
                    return False, f"Borrowing limit reached: you may hold at most {limit} books. Return a book first."
                if book["NumStorage"] <= 0 or book["NumCanBorrow"] <= 0:
                    return False, (
                        f"Insufficient stock: '{title}' has no copies available. "
                        "You can reserve it to join the queue."
                    )
                reservation = _fetch_one(
                    conn,
                    "SELECT RecordId, BookingState FROM user_book "
                    "WHERE StudentId = ? AND BookId = ? AND BorrowState = 0 AND BookingState > 0",
                    (sid, bid),
                )
                today = _today_str()
                if reservation is not None:
                    conn.execute(
                        "UPDATE user_book SET BorrowState = 1, BookingState = 0, BorrowTime = ?, "
                        "ReturnTime = NULL, UpdateTime = CURRENT_TIMESTAMP WHERE RecordId = ?",
                        (today, reservation["RecordId"]),
                    )
                    conn.execute(
                        "UPDATE user_book SET BookingState = BookingState - 1 "
                        "WHERE BookId = ? AND BorrowState = 0 AND BookingState > ?",
                        (bid, reservation["BookingState"]),
                    )
                    conn.execute(
                        "UPDATE book SET NumBookinged = MAX(NumBookinged - 1, 0) WHERE BookId = ?",
                        (bid,),
                    )
                else:
                    conn.execute(
                        "INSERT INTO user_book (StudentId, BookId, BorrowTime, ReturnTime, BorrowState, BookingState) "
                        "VALUES (?, ?, ?, NULL, 1, 0)",
                        (sid, bid, today),
                    )
                conn.execute(
                    "UPDATE book SET NumStorage = NumStorage - 1, NumCanBorrow = NumCanBorrow - 1, "
                    "UpdateTime = CURRENT_TIMESTAMP WHERE BookId = ?",
                    (bid,),
                )
                due = date.today() + timedelta(days=LOAN_PERIOD_DAYS)
        except DatabaseError as exc:
            return False, str(exc)
        log_operation("BORROW", sid, f"borrowed book '{bid}' ({title})")
        return True, f"Borrow successful: '{title}' (ID: {bid}). Please return it by {due.isoformat()}."

    def return_book(self, student_id, book_id):
        """Return one borrowed copy. Returns (bool success, str message)."""
        sid = clean_text(student_id)
        bid = clean_text(book_id)
        error = first_error(validator.validate_student_id(sid), validator.validate_book_id(bid))
        if error:
            return False, error
        next_student = None
        try:
            with db_manager.transaction() as conn:
                record = _fetch_one(
                    conn,
                    "SELECT RecordId FROM user_book WHERE StudentId = ? AND BookId = ? AND BorrowState = 1 "
                    "ORDER BY RecordId LIMIT 1",
                    (sid, bid),
                )
                if record is None:
                    return False, "No active loan of this book was found for this student ID."
                conn.execute(
                    "UPDATE user_book SET BorrowState = 0, ReturnTime = ?, UpdateTime = CURRENT_TIMESTAMP "
                    "WHERE RecordId = ?",
                    (_today_str(), record["RecordId"]),
                )
                conn.execute(
                    "UPDATE book SET NumStorage = NumStorage + 1, NumCanBorrow = NumCanBorrow + 1, "
                    "UpdateTime = CURRENT_TIMESTAMP WHERE BookId = ?",
                    (bid,),
                )
                head = _fetch_one(
                    conn,
                    "SELECT StudentId FROM user_book WHERE BookId = ? AND BorrowState = 0 AND BookingState > 0 "
                    "ORDER BY BookingState LIMIT 1",
                    (bid,),
                )
                next_student = head["StudentId"] if head else None
                title = _fetch_one(conn, "SELECT BookName FROM book WHERE BookId = ?", (bid,))["BookName"]
        except DatabaseError as exc:
            return False, str(exc)
        message = f"Return successful: '{title}' (ID: {bid})."
        if next_student:
            message += f" Next in the reservation queue: student {next_student} (please notify them)."
        log_operation("RETURN", sid, f"returned book '{bid}' ({title})")
        return True, message

    def reserve_book(self, student_id, book_id):
        """Join the reservation queue for an out-of-stock book. Returns (bool, str).

        Queue capacity equals the total number of copies (on shelf plus on loan).
        On success the message contains the queue number.
        """
        sid = clean_text(student_id)
        bid = clean_text(book_id)
        error = first_error(validator.validate_student_id(sid), validator.validate_book_id(bid))
        if error:
            return False, error
        try:
            with db_manager.transaction() as conn:
                user = _fetch_one(conn, "SELECT StudentId FROM user WHERE StudentId = ?", (sid,))
                if user is None:
                    return False, f"Student ID '{sid}' is not registered."
                book = _fetch_one(conn, "SELECT * FROM book WHERE BookId = ?", (bid,))
                if book is None:
                    return False, f"No book found with ID '{bid}'."
                title = book["BookName"]
                if book["NumCanBorrow"] > 0 and book["NumStorage"] > 0:
                    return False, f"'{title}' is currently available. Please borrow it directly."
                existing = _fetch_one(
                    conn,
                    "SELECT BookingState FROM user_book WHERE StudentId = ? AND BookId = ? "
                    "AND BorrowState = 0 AND BookingState > 0",
                    (sid, bid),
                )
                if existing is not None:
                    return False, (
                        f"You are already in the reservation queue for '{title}' "
                        f"(queue number {existing['BookingState']})."
                    )
                on_loan = _fetch_one(
                    conn,
                    "SELECT COUNT(*) AS c FROM user_book WHERE BookId = ? AND BorrowState = 1",
                    (bid,),
                )["c"]
                total_copies = book["NumStorage"] + on_loan
                if book["NumBookinged"] >= total_copies:
                    return False, f"The reservation queue for '{title}' is full."
                position = book["NumBookinged"] + 1
                conn.execute(
                    "INSERT INTO user_book (StudentId, BookId, BorrowTime, ReturnTime, BorrowState, BookingState) "
                    "VALUES (?, ?, ?, NULL, 0, ?)",
                    (sid, bid, _today_str(), position),
                )
                conn.execute(
                    "UPDATE book SET NumBookinged = ?, UpdateTime = CURRENT_TIMESTAMP WHERE BookId = ?",
                    (position, bid),
                )
        except DatabaseError as exc:
            return False, str(exc)
        log_operation("RESERVE", sid, f"reserved book '{bid}' queue={position}")
        return True, f"Reservation successful for '{title}'. Your queue number is {position}."

    def cancel_reservation(self, student_id, book_id):
        """Cancel a pending reservation and close the gap in the queue."""
        sid = clean_text(student_id)
        bid = clean_text(book_id)
        try:
            with db_manager.transaction() as conn:
                existing = _fetch_one(
                    conn,
                    "SELECT RecordId, BookingState FROM user_book WHERE StudentId = ? AND BookId = ? "
                    "AND BorrowState = 0 AND BookingState > 0",
                    (sid, bid),
                )
                if existing is None:
                    return False, "No pending reservation was found for this book."
                conn.execute("DELETE FROM user_book WHERE RecordId = ?", (existing["RecordId"],))
                conn.execute(
                    "UPDATE user_book SET BookingState = BookingState - 1 "
                    "WHERE BookId = ? AND BorrowState = 0 AND BookingState > ?",
                    (bid, existing["BookingState"]),
                )
                conn.execute(
                    "UPDATE book SET NumBookinged = MAX(NumBookinged - 1, 0) WHERE BookId = ?",
                    (bid,),
                )
        except DatabaseError as exc:
            return False, str(exc)
        log_operation("CANCEL_RESERVATION", sid, f"cancelled reservation for '{bid}'")
        return True, "Reservation cancelled. The queue has been updated."

    def get_user_history(self, student_id):
        """Return {'borrowed': [...], 'reserved': [...], 'returned': [...]} for a user."""
        sid = clean_text(student_id)
        rows = db_manager.execute_query(
            "SELECT u.RecordId, u.BookId, b.BookName, u.BorrowTime, u.ReturnTime, "
            "u.BorrowState, u.BookingState FROM user_book u "
            "JOIN book b ON b.BookId = u.BookId WHERE u.StudentId = ? ORDER BY u.RecordId",
            (sid,),
        )
        result = {"borrowed": [], "reserved": [], "returned": []}
        for row in rows:
            if row["BorrowState"] == 1:
                result["borrowed"].append(_enrich(row))
            elif row["BookingState"] > 0:
                result["reserved"].append(row)
            else:
                result["returned"].append(row)
        return result

    def get_all_active_loans(self):
        """Return every active loan with student, book and due-date information."""
        rows = db_manager.execute_query(
            "SELECT u.StudentId, u.BookId, b.BookName, u.BorrowTime FROM user_book u "
            "JOIN book b ON b.BookId = u.BookId WHERE u.BorrowState = 1 ORDER BY u.BorrowTime, u.RecordId"
        )
        return [_enrich(row) for row in rows]


borrow_service = BorrowService()
