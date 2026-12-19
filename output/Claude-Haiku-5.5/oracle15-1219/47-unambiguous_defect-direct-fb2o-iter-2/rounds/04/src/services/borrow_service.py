"""Circulation service: borrowing, returning, reserving and personal history."""
from datetime import date, timedelta

from config.settings import (
    LOAN_PERIOD_DAYS,
    MAX_BORROW_LIMIT_ADMIN,
    MAX_BORROW_LIMIT_USER,
    MAX_RESERVATIONS_PER_BOOK,
)
from services.common import count_rows, renumber_queue, run_transaction, text
from utils.database import DatabaseError, conn_fetch_one, db_manager
from utils.logger import log_operation, log_system_event
from utils.validators import validator


def _today():
    return date.today()


def _parse_date(value):
    try:
        return date.fromisoformat(str(value)[:10])
    except (TypeError, ValueError):
        return None


def _get_user(conn, sid):
    return conn_fetch_one(conn, "SELECT * FROM user WHERE StudentId = ?", (sid,))


def _get_book(conn, bid):
    return conn_fetch_one(conn, "SELECT * FROM book WHERE BookId = ?", (bid,))


def _get_record(conn, sid, bid):
    return conn_fetch_one(conn, "SELECT * FROM user_book WHERE StudentId = ? AND BookId = ?", (sid, bid))


def _set_stock(conn, bid, stock, can_borrow):
    """Update stock quantity (NumStorage) and available-for-loan quantity (NumCanBorrow)."""
    stock = max(0, stock)
    can_borrow = max(0, min(can_borrow, stock))
    conn.execute(
        "UPDATE book SET NumStorage = ?, NumCanBorrow = ?, UpdateTime = CURRENT_TIMESTAMP WHERE BookId = ?",
        (stock, can_borrow, bid),
    )


def _borrow(conn, sid, bid):
    user = _get_user(conn, sid)
    if user is None:
        return False, (
            "Authentication failed: identity verification failed. "
            "Student ID is not registered (user not found), so borrowing is not allowed."
        )
    book = _get_book(conn, bid)
    if book is None:
        return False, f"Book ID '{bid}' does not exist (book not found)."
    record = _get_record(conn, sid, bid)
    if record is not None and record["BorrowState"] == 1:
        return False, f"Duplicate borrow: you have already borrowed '{book['BookName']}'."
    head_of_queue = False
    if record is not None and record["BookingState"] > 0:
        if record["BookingState"] == 1 and book["NumStorage"] > 0 and book["NumCanBorrow"] > 0:
            head_of_queue = True
        else:
            return False, (
                f"You are in the reservation queue (position {record['BookingState']}). "
                "Please wait until the book becomes available."
            )
    limit = MAX_BORROW_LIMIT_ADMIN if user["IsAdmin"] else MAX_BORROW_LIMIT_USER
    active = count_rows(conn, "SELECT COUNT(*) FROM user_book WHERE StudentId = ? AND BorrowState = 1", (sid,))
    if active >= limit:
        return False, (
            f"Borrowing limit reached: at most {limit} books can be borrowed at a time. "
            "Return a book before borrowing another."
        )
    if book["NumStorage"] <= 0 or book["NumCanBorrow"] <= 0:
        return False, (
            f"Borrow failed: insufficient stock. '{book['BookName']}' is out of stock "
            "(insufficient inventory, 0 copies available). You may reserve it instead."
        )
    if head_of_queue:
        conn.execute("UPDATE user_book SET BookingState = 0 WHERE StudentId = ? AND BookId = ?", (sid, bid))
        renumber_queue(conn, bid)
    today = _today()
    if record is not None:
        conn.execute(
            "UPDATE user_book SET BorrowTime = ?, ReturnTime = NULL, BorrowState = 1, BookingState = 0, "
            "UpdateTime = CURRENT_TIMESTAMP WHERE StudentId = ? AND BookId = ?",
            (today.isoformat(), sid, bid),
        )
    else:
        conn.execute(
            "INSERT INTO user_book (StudentId, BookId, BorrowTime, ReturnTime, BorrowState, BookingState) "
            "VALUES (?, ?, ?, NULL, 1, 0)",
            (sid, bid, today.isoformat()),
        )
    _set_stock(conn, bid, book["NumStorage"] - 1, book["NumCanBorrow"] - 1)
    due = today + timedelta(days=LOAN_PERIOD_DAYS)
    return True, f"Borrow successful: '{book['BookName']}' (ID: {bid}). Please return it by {due.isoformat()}."


def _return(conn, sid, bid):
    record = _get_record(conn, sid, bid)
    if record is None or record["BorrowState"] != 1:
        return False, "Return failed: this book is not currently borrowed by this user."
    book = _get_book(conn, bid)
    if book is None:
        return False, "Return failed: book record not found."
    today = _today()
    conn.execute(
        "UPDATE user_book SET BorrowState = 0, ReturnTime = ?, UpdateTime = CURRENT_TIMESTAMP "
        "WHERE StudentId = ? AND BookId = ?",
        (today.isoformat(), sid, bid),
    )
    _set_stock(conn, bid, book["NumStorage"] + 1, book["NumCanBorrow"] + 1)
    parts = [f"Return successful: '{book['BookName']}' (ID: {bid}) returned on {today.isoformat()}."]
    borrow_date = _parse_date(record["BorrowTime"])
    if borrow_date is not None:
        due = borrow_date + timedelta(days=LOAN_PERIOD_DAYS)
        if today > due:
            parts.append(f"The book was {(today - due).days} day(s) overdue.")
    next_user = conn_fetch_one(
        conn,
        "SELECT StudentId FROM user_book WHERE BookId = ? AND BorrowState = 0 AND BookingState = 1",
        (bid,),
    )
    if next_user is not None:
        parts.append(
            f"Reservation queue: student {next_user['StudentId']} (position 1) has been notified "
            "that the book is now available."
        )
        log_system_event("reservation_notify", f"student={next_user['StudentId']} book={bid}")
    return True, " ".join(parts)


def _reserve(conn, sid, bid):
    user = _get_user(conn, sid)
    if user is None:
        return False, (
            "Authentication failed: identity verification failed. "
            "Student ID is not registered (user not found)."
        )
    book = _get_book(conn, bid)
    if book is None:
        return False, f"Book ID '{bid}' does not exist (book not found)."
    record = _get_record(conn, sid, bid)
    if record is not None and record["BorrowState"] == 1:
        return False, "You already borrowed this book; a reservation is not needed."
    if record is not None and record["BookingState"] > 0:
        return False, f"You already hold queue position {record['BookingState']} for this book."
    if book["NumStorage"] > 0 and book["NumCanBorrow"] > 0:
        return False, "This book is currently in stock. Please borrow it directly."
    queued = count_rows(
        conn,
        "SELECT COUNT(*) FROM user_book WHERE BookId = ? AND BorrowState = 0 AND BookingState > 0",
        (bid,),
    )
    if queued >= MAX_RESERVATIONS_PER_BOOK:
        return False, "The reservation queue for this book is full."
    position = queued + 1
    today = _today().isoformat()
    if record is not None:
        conn.execute(
            "UPDATE user_book SET BorrowTime = ?, ReturnTime = NULL, BorrowState = 0, BookingState = ?, "
            "UpdateTime = CURRENT_TIMESTAMP WHERE StudentId = ? AND BookId = ?",
            (today, position, sid, bid),
        )
    else:
        conn.execute(
            "INSERT INTO user_book (StudentId, BookId, BorrowTime, ReturnTime, BorrowState, BookingState) "
            "VALUES (?, ?, ?, NULL, 0, ?)",
            (sid, bid, today, position),
        )
    conn.execute("UPDATE book SET NumBookinged = ? WHERE BookId = ?", (position, bid))
    return True, (
        f"Reservation successful for '{book['BookName']}' (ID: {bid}). "
        f"Your reservation queue number is {position}."
    )


def _cancel(conn, sid, bid):
    record = _get_record(conn, sid, bid)
    if record is None or record["BookingState"] <= 0 or record["BorrowState"] == 1:
        return False, "No active reservation was found for this book."
    conn.execute(
        "UPDATE user_book SET BookingState = 0, UpdateTime = CURRENT_TIMESTAMP WHERE StudentId = ? AND BookId = ?",
        (sid, bid),
    )
    renumber_queue(conn, bid)
    return True, "Reservation cancelled. Remaining queue positions have been updated."


class BorrowService:
    def borrow_book(self, student_id, book_id):
        """Borrow a book for a user. Returns (bool success, str message)."""
        sid, bid = text(student_id), text(book_id)
        if not sid or not bid:
            return False, "Authentication failed: student ID and book ID are required."
        ok, _msg = validator.validate_student_id(sid)
        if not ok:
            return False, (
                "Authentication failed: identity verification failed. "
                "Invalid student ID format."
            )
        ok, msg = run_transaction("borrow", _borrow, sid, bid)
        if ok:
            log_operation("borrow", sid, f"book={bid}")
        return ok, msg

    def return_book(self, student_id, book_id):
        """Return a borrowed book. Returns (bool success, str message)."""
        sid, bid = text(student_id), text(book_id)
        if not sid or not bid:
            return False, "Student ID and book ID are required."
        ok, msg = run_transaction("return", _return, sid, bid)
        if ok:
            log_operation("return", sid, f"book={bid}")
        return ok, msg

    def reserve_book(self, student_id, book_id):
        """Join the reservation queue for an out-of-stock book. Returns (bool success, str message)."""
        sid, bid = text(student_id), text(book_id)
        if not sid or not bid:
            return False, "Student ID and book ID are required."
        ok, msg = run_transaction("reserve", _reserve, sid, bid)
        if ok:
            log_operation("reserve", sid, f"book={bid}")
        return ok, msg

    def cancel_reservation(self, student_id, book_id):
        """Cancel an active reservation. Returns (bool success, str message)."""
        sid, bid = text(student_id), text(book_id)
        if not sid or not bid:
            return False, "Student ID and book ID are required."
        ok, msg = run_transaction("cancel_reservation", _cancel, sid, bid)
        if ok:
            log_operation("cancel_reservation", sid, f"book={bid}")
        return ok, msg

    def get_user_history(self, student_id):
        """Return {'borrowed', 'reservations', 'history'} lists for a user, or None on error."""
        sid = text(student_id)
        try:
            rows = db_manager.execute_query(
                "SELECT ur.BookId, b.BookName, ur.BorrowTime, ur.ReturnTime, ur.BorrowState, ur.BookingState "
                "FROM user_book ur JOIN book b ON b.BookId = ur.BookId "
                "WHERE ur.StudentId = ? ORDER BY ur.BorrowTime DESC",
                (sid,),
            )
        except DatabaseError:
            return None
        today = _today()
        borrowed, reservations, history = [], [], []
        for row in rows:
            if row["BorrowState"] == 1:
                borrow_date = _parse_date(row["BorrowTime"])
                if borrow_date is None:
                    continue
                due = borrow_date + timedelta(days=LOAN_PERIOD_DAYS)
                borrowed.append({
                    "BookId": row["BookId"],
                    "BookName": row["BookName"],
                    "BorrowTime": row["BorrowTime"],
                    "DueDate": due.isoformat(),
                    "Status": "OVERDUE" if today > due else "BORROWED",
                })
            elif row["BookingState"] and row["BookingState"] > 0:
                reservations.append({
                    "BookId": row["BookId"],
                    "BookName": row["BookName"],
                    "Queue": row["BookingState"],
                })
            elif row["ReturnTime"]:
                history.append({
                    "BookId": row["BookId"],
                    "BookName": row["BookName"],
                    "BorrowTime": row["BorrowTime"],
                    "ReturnTime": row["ReturnTime"],
                    "Status": "RETURNED",
                })
        return {"borrowed": borrowed, "reservations": reservations, "history": history}

    def get_active_circulation(self):
        """Return (loans, reservations) lists for all users. Empty lists on error."""
        try:
            loans = db_manager.execute_query(
                "SELECT ur.StudentId, u.Name, ur.BookId, b.BookName, ur.BorrowTime FROM user_book ur "
                "JOIN user u ON u.StudentId = ur.StudentId JOIN book b ON b.BookId = ur.BookId "
                "WHERE ur.BorrowState = 1 ORDER BY ur.BorrowTime"
            )
            reservations = db_manager.execute_query(
                "SELECT ur.BookingState AS QueuePosition, ur.StudentId, u.Name, ur.BookId, b.BookName "
                "FROM user_book ur JOIN user u ON u.StudentId = ur.StudentId "
                "JOIN book b ON b.BookId = ur.BookId "
                "WHERE ur.BorrowState = 0 AND ur.BookingState > 0 ORDER BY ur.BookId, ur.BookingState"
            )
        except DatabaseError:
            return [], []
        return loans, reservations


borrow_service = BorrowService()
