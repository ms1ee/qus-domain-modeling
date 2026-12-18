"""Circulation service: borrowing, returning and the reservation queue."""
from datetime import date, timedelta

import config.settings as settings
from config.settings import LOAN_LIMIT, LOAN_PERIOD_DAYS
from services.auth_service import auth_service
from utils.database import DB_ERRORS, db_manager, fetch_all, fetch_one, scalar
from utils.logger import log_error, log_operation, log_system_event
from utils.validators import validator

ACTIVE_LOAN = "BorrowState = 1"
ACTIVE_RESERVATION = "BorrowState = 0 AND ReturnTime IS NULL AND BookingState > 0"

_DEFAULT_LOAN_LIMIT = LOAN_LIMIT


def _loan_limit() -> int:
    """Return the current loan limit, honouring changes made to this module or to config.settings."""
    if LOAN_LIMIT != _DEFAULT_LOAN_LIMIT:
        return LOAN_LIMIT
    return settings.LOAN_LIMIT


def today_str() -> str:
    return date.today().isoformat()


def due_date_for(borrow_time) -> str:
    return (date.fromisoformat(str(borrow_time)) + timedelta(days=LOAN_PERIOD_DAYS)).isoformat()


def _clean_ids(student_id, book_id):
    sid = "" if student_id is None else str(student_id).strip()
    bid = "" if book_id is None else str(book_id).strip()
    ok, err = validator.validate_student_id(sid)
    if not ok:
        return None, None, err
    ok, err = validator.validate_book_id(bid)
    if not ok:
        return None, None, err
    return sid, bid, ""


class BorrowService:
    def borrow_book(self, student_id, book_id):
        sid, bid, err = _clean_ids(student_id, book_id)
        if err:
            return False, err
        if not auth_service.is_logged_in():
            return False, "Authentication required: please log in before borrowing."
        if not auth_service.is_admin() and sid != auth_service.current_student_id():
            return False, "You can only borrow books for your own account."
        today = today_str()
        limit = _loan_limit()
        try:
            with db_manager.transaction() as conn:
                if fetch_one(conn, "SELECT StudentId FROM user WHERE StudentId = ?", (sid,)) is None:
                    return False, "Student ID not found."
                book = fetch_one(conn, "SELECT * FROM book WHERE BookId = ?", (bid,))
                if book is None:
                    return False, "Book ID not found."
                active_count = scalar(
                    conn, f"SELECT COUNT(*) FROM user_book WHERE StudentId = ? AND {ACTIVE_LOAN}", (sid,)
                )
                if active_count >= limit:
                    return False, (f"Borrowing limit reached: you may hold at most {limit} books. "
                                   "Return a book before borrowing again.")
                if scalar(conn, f"SELECT COUNT(*) FROM user_book WHERE StudentId = ? AND BookId = ? "
                                f"AND {ACTIVE_LOAN}", (sid, bid)) > 0:
                    return False, "You have already borrowed this book."

                reservation = fetch_one(
                    conn,
                    f"SELECT RecordId, BookingState FROM user_book WHERE StudentId = ? AND BookId = ? "
                    f"AND {ACTIVE_RESERVATION}",
                    (sid, bid),
                )
                if reservation is not None:
                    position = reservation["BookingState"]
                    if position != 1:
                        return False, (f"You are number {position} in the reservation queue. "
                                       "The book is not yet available for you.")
                    cursor = conn.execute(
                        "UPDATE book SET NumCanBorrow = NumCanBorrow - 1, NumBookinged = NumBookinged - 1, "
                        "UpdateTime = CURRENT_TIMESTAMP WHERE BookId = ? AND NumCanBorrow > 0 "
                        "AND NumBookinged > 0",
                        (bid,),
                    )
                    if cursor.rowcount == 0:
                        return False, "No copy is currently available for your reservation."
                    conn.execute(
                        "UPDATE user_book SET BorrowState = 1, BookingState = 0, BorrowTime = ?, "
                        "ReturnTime = NULL, UpdateTime = CURRENT_TIMESTAMP WHERE RecordId = ?",
                        (today, reservation["RecordId"]),
                    )
                    conn.execute(
                        "UPDATE user_book SET BookingState = BookingState - 1, "
                        "UpdateTime = CURRENT_TIMESTAMP WHERE BookId = ? AND BookingState > 1 "
                        "AND BorrowState = 0 AND ReturnTime IS NULL",
                        (bid,),
                    )
                else:
                    cursor = conn.execute(
                        "UPDATE book SET NumCanBorrow = NumCanBorrow - 1, UpdateTime = CURRENT_TIMESTAMP "
                        "WHERE BookId = ? AND NumCanBorrow - NumBookinged > 0",
                        (bid,),
                    )
                    if cursor.rowcount == 0:
                        return False, ("Insufficient stock: no copies are available for borrowing. "
                                       "You can reserve this book instead.")
                    conn.execute(
                        "INSERT INTO user_book (StudentId, BookId, BorrowTime, BorrowState, BookingState) "
                        "VALUES (?, ?, ?, 1, 0)",
                        (sid, bid, today),
                    )
                title = book["BookName"]
        except DB_ERRORS as exc:
            log_error("BORROW", str(exc))
            return False, "Borrow failed due to a database error. Please try again."
        log_operation("BORROW", auth_service.current_student_id(), f"reader={sid} book={bid}")
        return True, (f"Borrow successful: '{title}' (ID: {bid}). Borrow date: {today}, "
                      f"due date: {due_date_for(today)}.")

    def return_book(self, student_id, book_id):
        sid, bid, err = _clean_ids(student_id, book_id)
        if err:
            return False, err
        today = today_str()
        try:
            with db_manager.transaction() as conn:
                loan = fetch_one(
                    conn,
                    f"SELECT RecordId, BorrowTime FROM user_book WHERE StudentId = ? AND BookId = ? "
                    f"AND {ACTIVE_LOAN} ORDER BY BorrowTime, RecordId LIMIT 1",
                    (sid, bid),
                )
                if loan is None:
                    return False, "No active loan of this book was found under this student ID."
                book = fetch_one(conn, "SELECT BookName FROM book WHERE BookId = ?", (bid,))
                conn.execute(
                    "UPDATE user_book SET BorrowState = 0, ReturnTime = ?, UpdateTime = CURRENT_TIMESTAMP "
                    "WHERE RecordId = ?",
                    (today, loan["RecordId"]),
                )
                conn.execute(
                    "UPDATE book SET NumCanBorrow = NumCanBorrow + 1, UpdateTime = CURRENT_TIMESTAMP "
                    "WHERE BookId = ?",
                    (bid,),
                )
                head = fetch_one(
                    conn,
                    "SELECT StudentId FROM user_book WHERE BookId = ? AND BorrowState = 0 "
                    "AND ReturnTime IS NULL AND BookingState = 1",
                    (bid,),
                )
                title = book["BookName"] if book else bid
                days_late = (date.today() - date.fromisoformat(str(loan["BorrowTime"]))).days - LOAN_PERIOD_DAYS
        except DB_ERRORS as exc:
            log_error("RETURN", str(exc))
            return False, "Return failed due to a database error. Please try again."

        message = f"Return successful: '{title}' (ID: {bid}) returned on {today}."
        if days_late > 0:
            message += f" The book was {days_late} day(s) overdue."
        if head is not None:
            message += f" Reservation queue: student {head['StudentId']} is next and has been notified."
            log_system_event("RESERVATION_NOTICE", f"book={bid} student={head['StudentId']} available")
        log_operation("RETURN", auth_service.current_student_id(), f"reader={sid} book={bid}")
        return True, message

    def reserve_book(self, student_id, book_id):
        sid, bid, err = _clean_ids(student_id, book_id)
        if err:
            return False, err
        try:
            with db_manager.transaction() as conn:
                if fetch_one(conn, "SELECT StudentId FROM user WHERE StudentId = ?", (sid,)) is None:
                    return False, "Student ID not found."
                book = fetch_one(conn, "SELECT * FROM book WHERE BookId = ?", (bid,))
                if book is None:
                    return False, "Book ID not found."
                if scalar(conn, f"SELECT COUNT(*) FROM user_book WHERE StudentId = ? AND BookId = ? "
                                f"AND {ACTIVE_LOAN}", (sid, bid)) > 0:
                    return False, "You currently have this book on loan."
                existing = fetch_one(
                    conn,
                    f"SELECT BookingState FROM user_book WHERE StudentId = ? AND BookId = ? "
                    f"AND {ACTIVE_RESERVATION}",
                    (sid, bid),
                )
                if existing is not None:
                    return False, (f"You already have a reservation for this book "
                                   f"(queue number {existing['BookingState']}).")
                if int(book["NumCanBorrow"]) - int(book["NumBookinged"]) > 0:
                    return False, "Copies are currently available. Please borrow the book directly."
                if int(book["NumStorage"]) == 0:
                    return False, "The library holds no copies of this book, so it cannot be reserved."
                if int(book["NumBookinged"]) >= int(book["NumStorage"]):
                    return False, "The reservation queue for this book is full."
                queue_no = int(book["NumBookinged"]) + 1
                conn.execute(
                    "INSERT INTO user_book (StudentId, BookId, BorrowTime, BorrowState, BookingState) "
                    "VALUES (?, ?, ?, 0, ?)",
                    (sid, bid, today_str(), queue_no),
                )
                conn.execute(
                    "UPDATE book SET NumBookinged = NumBookinged + 1, UpdateTime = CURRENT_TIMESTAMP "
                    "WHERE BookId = ?",
                    (bid,),
                )
                title = book["BookName"]
        except DB_ERRORS as exc:
            log_error("RESERVE", str(exc))
            return False, "Reservation failed due to a database error. Please try again."
        log_operation("RESERVE", auth_service.current_student_id(), f"reader={sid} book={bid} queue={queue_no}")
        return True, f"Reservation successful for '{title}'. Your queue number is {queue_no}."

    def cancel_reservation(self, student_id, book_id):
        sid, bid, err = _clean_ids(student_id, book_id)
        if err:
            return False, err
        try:
            with db_manager.transaction() as conn:
                reservation = fetch_one(
                    conn,
                    f"SELECT RecordId, BookingState FROM user_book WHERE StudentId = ? AND BookId = ? "
                    f"AND {ACTIVE_RESERVATION}",
                    (sid, bid),
                )
                if reservation is None:
                    return False, "You have no active reservation for this book."
                position = reservation["BookingState"]
                conn.execute("DELETE FROM user_book WHERE RecordId = ?", (reservation["RecordId"],))
                conn.execute(
                    "UPDATE user_book SET BookingState = BookingState - 1, UpdateTime = CURRENT_TIMESTAMP "
                    "WHERE BookId = ? AND BookingState > ? AND BorrowState = 0 AND ReturnTime IS NULL",
                    (bid, position),
                )
                conn.execute(
                    "UPDATE book SET NumBookinged = NumBookinged - 1, UpdateTime = CURRENT_TIMESTAMP "
                    "WHERE BookId = ? AND NumBookinged > 0",
                    (bid,),
                )
        except DB_ERRORS as exc:
            log_error("CANCEL_RESERVE", str(exc))
            return False, "Cancellation failed due to a database error."
        log_operation("CANCEL_RESERVATION", auth_service.current_student_id(), f"reader={sid} book={bid}")
        return True, f"Reservation for book {bid} has been cancelled."

    def get_user_loans(self, student_id):
        """Return borrowed, reserved and historical records for a reader, or None on error."""
        sid = "" if student_id is None else str(student_id).strip()
        try:
            with db_manager.connection() as conn:
                rows = fetch_all(
                    conn,
                    "SELECT ur.RecordId, ur.BookId, b.BookName, b.Auth, ur.BorrowTime, ur.ReturnTime, "
                    "ur.BorrowState, ur.BookingState FROM user_book ur "
                    "LEFT JOIN book b ON b.BookId = ur.BookId WHERE ur.StudentId = ? "
                    "ORDER BY ur.BorrowTime DESC, ur.RecordId DESC",
                    (sid,),
                )
        except DB_ERRORS as exc:
            log_error("HISTORY", str(exc))
            return None

        today = date.today()
        borrowed, reservations, history = [], [], []
        for row in rows:
            if row["BorrowState"] == 1:
                due = due_date_for(row["BorrowTime"])
                row["DueDate"] = due
                row["Status"] = "OVERDUE" if date.fromisoformat(due) < today else "On time"
                borrowed.append(row)
            elif row["BookingState"] and row["BookingState"] > 0 and row["ReturnTime"] is None:
                row["Status"] = "Ready to borrow" if row["BookingState"] == 1 else "Waiting"
                reservations.append(row)
            else:
                history.append(row)
        reservations.sort(key=lambda item: item["BookingState"])
        return {"borrowed": borrowed, "reservations": reservations, "history": history}

    def get_overdue_loans(self):
        """Return all active loans whose due date has passed, or an empty list on error."""
        try:
            with db_manager.connection() as conn:
                rows = fetch_all(
                    conn,
                    "SELECT ur.StudentId, u.Name, ur.BookId, b.BookName, ur.BorrowTime FROM user_book ur "
                    "JOIN user u ON u.StudentId = ur.StudentId JOIN book b ON b.BookId = ur.BookId "
                    "WHERE ur.BorrowState = 1 ORDER BY ur.BorrowTime",
                )
        except DB_ERRORS as exc:
            log_error("OVERDUE", str(exc))
            return []
        today = date.today()
        overdue = []
        for row in rows:
            due = due_date_for(row["BorrowTime"])
            if date.fromisoformat(due) < today:
                row["DueDate"] = due
                overdue.append(row)
        return overdue


borrow_service = BorrowService()
