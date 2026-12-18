"""Circulation: borrow, return, reserve and reservation queue management."""
from datetime import date, timedelta

from config import settings
from services.auth_service import auth_service
from utils.database import db_manager, DatabaseError, BusinessRuleError
from utils.logger import log_operation
from utils.validators import validator


def _clean(value):
    return "" if value is None else str(value).strip()


def _operator():
    user = auth_service.current_user
    return user["StudentId"] if user else "system"


def calculate_due_date(borrow_time):
    """Return the due date (YYYY-MM-DD) for a loan starting on borrow_time."""
    try:
        start = date.fromisoformat(str(borrow_time))
    except ValueError:
        return None
    return (start + timedelta(days=settings.LOAN_PERIOD_DAYS)).isoformat()


def is_overdue(borrow_time, today=None):
    due = calculate_due_date(borrow_time)
    if due is None:
        return False
    today = today or date.today()
    return today > date.fromisoformat(due)


class BorrowService:

    def _prepare(self, student_id, book_id):
        sid = _clean(student_id)
        bid = _clean(book_id)
        ok, msg = validator.validate_student_id(sid)
        if not ok:
            return None, None, msg
        ok, msg = validator.validate_book_id(bid)
        if not ok:
            return None, None, msg
        return sid, bid, None

    def borrow_book(self, student_id, book_id):
        sid, bid, error = self._prepare(student_id, book_id)
        if error:
            return False, error
        today = date.today().isoformat()

        def _work(conn):
            if conn.execute("SELECT 1 FROM user WHERE StudentId = ?", (sid,)).fetchone() is None:
                raise BusinessRuleError("Student ID does not exist. Please register first.")
            book = conn.execute(
                "SELECT BookName, NumStorage, NumCanBorrow, NumBookinged FROM book WHERE BookId = ?",
                (bid,)).fetchone()
            if book is None:
                raise BusinessRuleError(f"Book ID '{bid}' does not exist.")
            active = conn.execute(
                "SELECT COUNT(*) AS c FROM user_book WHERE StudentId = ? AND BorrowState = 1",
                (sid,)).fetchone()["c"]
            if active >= settings.MAX_BORROW_LIMIT:
                raise BusinessRuleError(
                    f"Borrowing limit reached ({settings.MAX_BORROW_LIMIT} books). "
                    "Return a book before borrowing another.")
            if conn.execute(
                    "SELECT 1 FROM user_book WHERE StudentId = ? AND BookId = ? AND BorrowState = 1",
                    (sid, bid)).fetchone():
                raise BusinessRuleError("You have already borrowed this book.")
            reservation = conn.execute(
                "SELECT RecordId, BookingState FROM user_book "
                "WHERE StudentId = ? AND BookId = ? AND BookingState > 0 ORDER BY RecordId LIMIT 1",
                (sid, bid)).fetchone()
            available = int(book["NumCanBorrow"] or 0)
            if available <= 0:
                raise BusinessRuleError(
                    f"Insufficient stock for '{book['BookName']}'. "
                    "Use 'Reserve book' to join the waiting queue.")
            if reservation is None and available <= int(book["NumBookinged"] or 0):
                raise BusinessRuleError(
                    "All available copies are reserved for users in the queue. "
                    "Please reserve the book instead.")
            if reservation is not None:
                conn.execute(
                    "UPDATE user_book SET BorrowState = 1, BookingState = 0, BorrowTime = ?, "
                    "ReturnTime = NULL, UpdateTime = datetime('now','localtime') WHERE RecordId = ?",
                    (today, reservation["RecordId"]))
                conn.execute(
                    "UPDATE user_book SET BookingState = BookingState - 1 "
                    "WHERE BookId = ? AND BookingState > ?",
                    (bid, reservation["BookingState"]))
                conn.execute(
                    "UPDATE book SET NumBookinged = MAX(0, NumBookinged - 1) WHERE BookId = ?",
                    (bid,))
            else:
                conn.execute(
                    "INSERT INTO user_book (StudentId, BookId, BorrowTime, ReturnTime, "
                    "BorrowState, BookingState) VALUES (?, ?, ?, NULL, 1, 0)",
                    (sid, bid, today))
            conn.execute(
                "UPDATE book SET NumStorage = NumStorage - 1, NumCanBorrow = NumCanBorrow - 1, "
                "UpdateTime = datetime('now','localtime') WHERE BookId = ?", (bid,))
            return {"title": book["BookName"], "due": calculate_due_date(today)}

        try:
            info = db_manager.run_in_transaction(_work)
        except (BusinessRuleError, DatabaseError) as exc:
            return False, str(exc)
        log_operation("BORROW", sid, f"borrowed book_id={bid}")
        return True, (f"Borrow successful: '{info['title']}' (ID {bid}). "
                      f"Due date: {info['due']} ({settings.LOAN_PERIOD_DAYS} days).")

    def return_book(self, student_id, book_id):
        sid, bid, error = self._prepare(student_id, book_id)
        if error:
            return False, error
        today = date.today()

        def _work(conn):
            loan = conn.execute(
                "SELECT RecordId, BorrowTime FROM user_book "
                "WHERE StudentId = ? AND BookId = ? AND BorrowState = 1 ORDER BY RecordId LIMIT 1",
                (sid, bid)).fetchone()
            if loan is None:
                raise BusinessRuleError("No active loan of this book was found for this student ID.")
            book = conn.execute("SELECT BookName FROM book WHERE BookId = ?", (bid,)).fetchone()
            conn.execute(
                "UPDATE user_book SET BorrowState = 0, ReturnTime = ?, "
                "UpdateTime = datetime('now','localtime') WHERE RecordId = ?",
                (today.isoformat(), loan["RecordId"]))
            conn.execute(
                "UPDATE book SET NumStorage = NumStorage + 1, NumCanBorrow = NumCanBorrow + 1, "
                "UpdateTime = datetime('now','localtime') WHERE BookId = ?", (bid,))
            waiting = conn.execute(
                "SELECT StudentId FROM user_book WHERE BookId = ? AND BookingState > 0 "
                "ORDER BY BookingState LIMIT 1", (bid,)).fetchone()
            days = (today - date.fromisoformat(str(loan["BorrowTime"]))).days
            return {
                "title": book["BookName"] if book else bid,
                "days": days,
                "next": waiting["StudentId"] if waiting else None,
            }

        try:
            info = db_manager.run_in_transaction(_work)
        except (BusinessRuleError, DatabaseError) as exc:
            return False, str(exc)
        message = f"Return successful: '{info['title']}' (ID {bid}). Return date: {today.isoformat()}."
        if info["days"] > settings.LOAN_PERIOD_DAYS:
            message += (f" Note: the book was kept {info['days']} days "
                        f"(loan period is {settings.LOAN_PERIOD_DAYS} days; it was overdue).")
        if info["next"]:
            message += f" Notification: user {info['next']} is next in the reservation queue."
            log_operation("RESERVATION_NOTIFY", info["next"], f"book_id={bid} available")
        log_operation("RETURN", sid, f"returned book_id={bid}")
        return True, message

    def reserve_book(self, student_id, book_id):
        sid, bid, error = self._prepare(student_id, book_id)
        if error:
            return False, error
        today = date.today().isoformat()

        def _work(conn):
            if conn.execute("SELECT 1 FROM user WHERE StudentId = ?", (sid,)).fetchone() is None:
                raise BusinessRuleError("Student ID does not exist. Please register first.")
            book = conn.execute(
                "SELECT BookName, NumStorage, NumCanBorrow, NumBookinged FROM book WHERE BookId = ?",
                (bid,)).fetchone()
            if book is None:
                raise BusinessRuleError(f"Book ID '{bid}' does not exist.")
            if int(book["NumCanBorrow"] or 0) > 0:
                raise BusinessRuleError(
                    f"'{book['BookName']}' is currently available. Please borrow it instead of reserving.")
            if conn.execute(
                    "SELECT 1 FROM user_book WHERE StudentId = ? AND BookId = ? "
                    "AND (BorrowState = 1 OR BookingState > 0)", (sid, bid)).fetchone():
                raise BusinessRuleError("You already borrow or have reserved this book.")
            loans = conn.execute(
                "SELECT COUNT(*) AS c FROM user_book WHERE BookId = ? AND BorrowState = 1",
                (bid,)).fetchone()["c"]
            capacity = int(book["NumStorage"] or 0) + int(loans)
            queued = int(book["NumBookinged"] or 0)
            if queued >= capacity:
                raise BusinessRuleError("The reservation queue for this book is full.")
            position = queued + 1
            conn.execute(
                "INSERT INTO user_book (StudentId, BookId, BorrowTime, ReturnTime, BorrowState, "
                "BookingState) VALUES (?, ?, ?, NULL, 0, ?)", (sid, bid, today, position))
            conn.execute(
                "UPDATE book SET NumBookinged = NumBookinged + 1, "
                "UpdateTime = datetime('now','localtime') WHERE BookId = ?", (bid,))
            return {"title": book["BookName"], "position": position}

        try:
            info = db_manager.run_in_transaction(_work)
        except (BusinessRuleError, DatabaseError) as exc:
            return False, str(exc)
        log_operation("RESERVE", sid, f"reserved book_id={bid} queue={info['position']}")
        return True, (f"Reservation successful for '{info['title']}' (ID {bid}). "
                      f"Your queue number is {info['position']}.")

    def cancel_reservation(self, student_id, book_id):
        sid, bid, error = self._prepare(student_id, book_id)
        if error:
            return False, error

        def _work(conn):
            row = conn.execute(
                "SELECT RecordId, BookingState FROM user_book "
                "WHERE StudentId = ? AND BookId = ? AND BookingState > 0",
                (sid, bid)).fetchone()
            if row is None:
                raise BusinessRuleError("No reservation for this book was found for this student ID.")
            conn.execute("DELETE FROM user_book WHERE RecordId = ?", (row["RecordId"],))
            conn.execute(
                "UPDATE user_book SET BookingState = BookingState - 1 "
                "WHERE BookId = ? AND BookingState > ?", (bid, row["BookingState"]))
            conn.execute(
                "UPDATE book SET NumBookinged = MAX(0, NumBookinged - 1) WHERE BookId = ?", (bid,))
            return True

        try:
            db_manager.run_in_transaction(_work)
        except (BusinessRuleError, DatabaseError) as exc:
            return False, str(exc)
        log_operation("RESERVE_CANCEL", sid, f"cancelled reservation book_id={bid}")
        return True, "Reservation cancelled. The queue has been updated."

    def get_circulation_for_user(self, student_id):
        """Return {'borrowed': [...], 'reserved': [...], 'history': [...]} or None on error."""
        sid = _clean(student_id)
        try:
            borrowed = db_manager.execute_query(
                "SELECT u.BookId AS BookId, b.BookName AS BookName, u.BorrowTime AS BorrowTime "
                "FROM user_book u LEFT JOIN book b ON b.BookId = u.BookId "
                "WHERE u.StudentId = ? AND u.BorrowState = 1 ORDER BY u.BorrowTime, u.RecordId",
                (sid,))
            reserved = db_manager.execute_query(
                "SELECT u.BookingState AS QueuePosition, u.BookId AS BookId, "
                "b.BookName AS BookName FROM user_book u LEFT JOIN book b ON b.BookId = u.BookId "
                "WHERE u.StudentId = ? AND u.BookingState > 0 ORDER BY u.BookId, u.BookingState",
                (sid,))
            history = db_manager.execute_query(
                "SELECT u.BookId AS BookId, b.BookName AS BookName, u.BorrowTime AS BorrowTime, "
                "u.ReturnTime AS ReturnTime FROM user_book u LEFT JOIN book b ON b.BookId = u.BookId "
                "WHERE u.StudentId = ? AND u.BorrowState = 0 AND u.BookingState = 0 "
                "ORDER BY u.ReturnTime DESC, u.RecordId DESC", (sid,))
        except DatabaseError:
            return None
        today = date.today()
        for row in borrowed:
            row["DueDate"] = calculate_due_date(row["BorrowTime"]) or "-"
            row["Status"] = "OVERDUE" if is_overdue(row["BorrowTime"], today) else "On time"
        return {"borrowed": borrowed, "reserved": reserved, "history": history}

    def count_active_loans_for_user(self, student_id):
        try:
            return db_manager.execute_query(
                "SELECT COUNT(*) AS c FROM user_book WHERE StudentId = ? AND BorrowState = 1",
                (_clean(student_id),))[0]["c"]
        except DatabaseError:
            return 0


borrow_service = BorrowService()
