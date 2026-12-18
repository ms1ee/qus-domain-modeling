"""Circulation service: borrowing, returning, reserving and cancelling reservations."""
from datetime import date, timedelta

from config import settings
from services.book_service import book_service
from services.user_service import user_service
from utils.database import db_manager, DatabaseError
from utils.logger import log_operation, log_error, log_system_event


def _clean(value):
    return "" if value is None else str(value).strip()


def _today():
    return date.today().isoformat()


def _due_date(borrow_day):
    return (date.fromisoformat(borrow_day) + timedelta(days=settings.LOAN_PERIOD_DAYS)).isoformat()


def _fetch_one(conn, sql, params=()):
    row = conn.execute(sql, params).fetchone()
    return dict(row) if row is not None else None


def borrow_limit_for(user):
    """Return the maximum number of books the user may hold at once."""
    if int(user.get("IsAdmin") or 0) == 1:
        return settings.ADMIN_BORROW_LIMIT
    return settings.REGULAR_BORROW_LIMIT


class BorrowService:
    """Business rules for borrowing, returning and reserving books (all in transactions)."""

    def borrow_book(self, student_id, book_id):
        sid = _clean(student_id)
        bid = _clean(book_id)
        if not sid:
            return False, "Please log in before borrowing books."
        user = user_service.get_user_by_id(sid)
        if user is None:
            return False, f"User {sid} was not found. Please register or log in again."
        if not bid:
            return False, "Book ID cannot be empty."

        details = {}
        try:
            with db_manager.transaction() as conn:
                book = _fetch_one(conn, "SELECT * FROM book WHERE BookId = ?", (bid,))
                if book is None:
                    return False, f"Book {bid} does not exist."
                record = _fetch_one(conn,
                                    "SELECT * FROM user_book WHERE StudentId = ? AND BookId = ?", (sid, bid))
                if record and int(record["BorrowState"] or 0) == 1:
                    return False, "Duplicate borrow: you already have this book on loan. Return it first."

                active = _fetch_one(conn,
                                    "SELECT COUNT(*) AS cnt FROM user_book WHERE StudentId = ? AND BorrowState = 1",
                                    (sid,))["cnt"]
                limit = borrow_limit_for(user)
                if active >= limit:
                    return False, f"Borrowing limit reached: you may hold at most {limit} books."

                queue_pos = int(record["BookingState"] or 0) if record else 0
                if queue_pos > 0:
                    if queue_pos != 1:
                        return False, (f"Your reservation is in queue position {queue_pos}. "
                                       f"You can borrow once you reach position 1.")
                    if book["NumCanBorrow"] < 1:
                        return False, "Insufficient stock: no copy is available for your reservation yet."
                else:
                    if book["NumCanBorrow"] <= 0:
                        return False, (f"Insufficient stock: '{book['BookName']}' is currently out of stock. "
                                       f"You can reserve it instead.")
                    if book["NumCanBorrow"] <= book["NumBookinged"]:
                        return False, ("All free copies are reserved for other users. "
                                       "Please join the reservation queue.")

                today = _today()
                conn.execute(
                    "UPDATE book SET NumCanBorrow = NumCanBorrow - 1, UpdateTime = CURRENT_TIMESTAMP "
                    "WHERE BookId = ?", (bid,))
                if queue_pos > 0:
                    conn.execute("UPDATE book SET NumBookinged = NumBookinged - 1 WHERE BookId = ?", (bid,))
                    conn.execute(
                        "UPDATE user_book SET BookingState = BookingState - 1 "
                        "WHERE BookId = ? AND BookingState > ?", (bid, queue_pos))
                if record:
                    conn.execute(
                        "UPDATE user_book SET BorrowTime = ?, ReturnTime = NULL, BorrowState = 1, "
                        "BookingState = 0, UpdateTime = CURRENT_TIMESTAMP WHERE StudentId = ? AND BookId = ?",
                        (today, sid, bid))
                else:
                    conn.execute(
                        "INSERT INTO user_book (StudentId, BookId, BorrowTime, ReturnTime, BorrowState, BookingState) "
                        "VALUES (?, ?, ?, NULL, 1, 0)", (sid, bid, today))
                conn.execute(
                    "INSERT INTO circulation_history (StudentId, BookId, BorrowTime, ReturnTime) "
                    "VALUES (?, ?, ?, NULL)", (sid, bid, today))
                details.update(title=book["BookName"], due=_due_date(today))
        except DatabaseError:
            return False, "Borrowing failed because of a database error. Please try again."

        log_operation("borrow", sid, f"book={bid}")
        return True, (f"Borrow successful: '{details['title']}' (ID {bid}). "
                      f"Please return it by {details['due']}.")

    def return_book(self, student_id, book_id):
        sid = _clean(student_id)
        bid = _clean(book_id)
        if not sid:
            return False, "Please log in before returning books."
        if not bid:
            return False, "Book ID cannot be empty."

        details = {}
        try:
            with db_manager.transaction() as conn:
                record = _fetch_one(conn,
                                    "SELECT * FROM user_book WHERE StudentId = ? AND BookId = ?", (sid, bid))
                if record is None or int(record["BorrowState"] or 0) != 1:
                    return False, "Return failed: you do not have this book on loan."
                book = _fetch_one(conn, "SELECT * FROM book WHERE BookId = ?", (bid,))
                if book is None:
                    return False, f"Book {bid} does not exist."

                today = _today()
                conn.execute(
                    "UPDATE user_book SET BorrowState = 0, ReturnTime = ?, UpdateTime = CURRENT_TIMESTAMP "
                    "WHERE StudentId = ? AND BookId = ?", (today, sid, bid))
                conn.execute(
                    "UPDATE book SET NumCanBorrow = MIN(NumCanBorrow + 1, NumStorage), "
                    "UpdateTime = CURRENT_TIMESTAMP WHERE BookId = ?", (bid,))
                conn.execute(
                    "UPDATE circulation_history SET ReturnTime = ? WHERE HistoryId = ("
                    "SELECT HistoryId FROM circulation_history WHERE StudentId = ? AND BookId = ? "
                    "AND ReturnTime IS NULL ORDER BY HistoryId DESC LIMIT 1)", (today, sid, bid))
                next_user = _fetch_one(conn,
                                       "SELECT StudentId FROM user_book WHERE BookId = ? "
                                       "AND BookingState = 1 AND BorrowState = 0", (bid,))
                details.update(title=book["BookName"], today=today,
                               next_user=next_user["StudentId"] if next_user else None)
        except DatabaseError:
            return False, "Return failed because of a database error. Please try again."

        message = (f"Return successful: '{details['title']}' (ID {bid}) returned on {details['today']}. "
                   f"Stock has been updated.")
        if details["next_user"]:
            message += f" Reserved user {details['next_user']} (queue #1) has been notified and can borrow it."
            log_system_event("reservation_notice",
                             f"book={bid} user={details['next_user']} is first in queue")
        log_operation("return", sid, f"book={bid}")
        return True, message

    def reserve_book(self, student_id, book_id):
        sid = _clean(student_id)
        bid = _clean(book_id)
        if not sid:
            return False, "Please log in before reserving books."
        if user_service.get_user_by_id(sid) is None:
            return False, f"User {sid} was not found."
        if not bid:
            return False, "Book ID cannot be empty."

        details = {}
        try:
            with db_manager.transaction() as conn:
                book = _fetch_one(conn, "SELECT * FROM book WHERE BookId = ?", (bid,))
                if book is None:
                    return False, f"Book {bid} does not exist."
                record = _fetch_one(conn,
                                    "SELECT * FROM user_book WHERE StudentId = ? AND BookId = ?", (sid, bid))
                if record and int(record["BorrowState"] or 0) == 1:
                    return False, "You already have this book on loan."
                if record and int(record["BookingState"] or 0) > 0:
                    return False, (f"You are already in the reservation queue "
                                   f"(position {record['BookingState']}).")
                if book["NumCanBorrow"] > book["NumBookinged"]:
                    return False, (f"'{book['BookName']}' has free copies now. "
                                   f"Please borrow it directly instead of reserving.")
                if book["NumBookinged"] >= book["NumStorage"]:
                    return False, ("The reservation queue is full for this book "
                                   "(reservations are limited to the stock quantity).")

                position = book["NumBookinged"] + 1
                today = _today()
                conn.execute(
                    "UPDATE book SET NumBookinged = NumBookinged + 1, UpdateTime = CURRENT_TIMESTAMP "
                    "WHERE BookId = ?", (bid,))
                if record:
                    conn.execute(
                        "UPDATE user_book SET BorrowTime = ?, ReturnTime = NULL, BorrowState = 0, "
                        "BookingState = ?, UpdateTime = CURRENT_TIMESTAMP WHERE StudentId = ? AND BookId = ?",
                        (today, position, sid, bid))
                else:
                    conn.execute(
                        "INSERT INTO user_book (StudentId, BookId, BorrowTime, ReturnTime, BorrowState, BookingState) "
                        "VALUES (?, ?, ?, NULL, 0, ?)", (sid, bid, today, position))
                details.update(title=book["BookName"], position=position)
        except DatabaseError:
            return False, "Reservation failed because of a database error. Please try again."

        log_operation("reserve", sid, f"book={bid} queue={details['position']}")
        return True, (f"Reservation successful for '{details['title']}'. "
                      f"Your queue number is {details['position']}.")

    def cancel_reservation(self, student_id, book_id):
        sid = _clean(student_id)
        bid = _clean(book_id)
        if not sid or not bid:
            return False, "Student ID and Book ID are required."
        try:
            with db_manager.transaction() as conn:
                record = _fetch_one(conn,
                                    "SELECT * FROM user_book WHERE StudentId = ? AND BookId = ?", (sid, bid))
                queue_pos = int(record["BookingState"] or 0) if record else 0
                if queue_pos <= 0:
                    return False, "You do not have an active reservation for this book."
                conn.execute(
                    "UPDATE user_book SET BookingState = 0, UpdateTime = CURRENT_TIMESTAMP "
                    "WHERE StudentId = ? AND BookId = ?", (sid, bid))
                conn.execute(
                    "UPDATE user_book SET BookingState = BookingState - 1 "
                    "WHERE BookId = ? AND BookingState > ?", (bid, queue_pos))
                conn.execute(
                    "UPDATE book SET NumBookinged = MAX(NumBookinged - 1, 0) WHERE BookId = ?", (bid,))
        except DatabaseError:
            return False, "Cancellation failed because of a database error."
        log_operation("cancel_reservation", sid, f"book={bid}")
        return True, f"Reservation for book {bid} has been cancelled."


borrow_service = BorrowService()
