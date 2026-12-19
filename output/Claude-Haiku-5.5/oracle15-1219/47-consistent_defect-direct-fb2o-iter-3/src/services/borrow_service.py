"""Circulation service: borrowing, returning and the reservation queue.

All state-changing operations run inside a database transaction so that the
book inventory and the circulation records always stay consistent.
"""
from datetime import date, timedelta

from config.settings import BORROW_LIMIT_ADMIN, BORROW_LIMIT_USER, LOAN_PERIOD_DAYS, MAX_COPIES_PER_USER
from services.auth_service import auth_service
from utils.database import DatabaseError, db_manager
from utils.logger import log_error, log_operation
from utils.validators import validator


class BorrowError(Exception):
    """A business rule was violated; the message is shown to the user."""


def _today() -> str:
    return date.today().isoformat()


def _due_date(borrow_time) -> date:
    return date.fromisoformat(str(borrow_time)) + timedelta(days=LOAN_PERIOD_DAYS)


def _annotate_loan(row: dict) -> dict:
    due = _due_date(row["BorrowTime"])
    row["DueDate"] = due.isoformat()
    row["Overdue"] = "Yes" if date.today() > due else "No"
    return row


def _clean_ids(student_id, book_id):
    sid = "" if student_id is None else str(student_id).strip()
    bid = "" if book_id is None else str(book_id).strip()
    valid, error = validator.validate_student_id(sid)
    if not valid:
        return None, None, error
    valid, error = validator.validate_book_id(bid)
    if not valid:
        return None, None, error
    return sid, bid, ""


def _fetch_user(conn, sid):
    row = conn.execute("SELECT StudentId, IsAdmin FROM user WHERE StudentId = ?", (sid,)).fetchone()
    if row is None:
        raise BorrowError("Student ID not found. Please register the account first.")
    return row


def _ensure_borrower(conn, sid):
    """Reservations may be made by an unregistered student ID; a placeholder account is created.
    The placeholder has an empty password, so it can never log in."""
    row = conn.execute("SELECT StudentId, IsAdmin FROM user WHERE StudentId = ?", (sid,)).fetchone()
    if row is not None:
        return row
    conn.execute(
        "INSERT INTO user (StudentId, Name, Password, IsAdmin, tel) VALUES (?, ?, '', 0, NULL)",
        (sid, sid[:20]),
    )
    return {"StudentId": sid, "IsAdmin": 0}


def _fetch_book(conn, bid):
    row = conn.execute("SELECT * FROM book WHERE BookId = ?", (bid,)).fetchone()
    if row is None:
        raise BorrowError("Book ID not found in the library catalogue.")
    return row


def _count(conn, sql, params) -> int:
    return int(conn.execute(sql, params).fetchone()["c"])


def _pending_reservation(conn, sid, bid):
    return conn.execute(
        "SELECT RecordId, BookingState FROM user_book "
        "WHERE StudentId = ? AND BookId = ? AND BorrowState = 0 AND BookingState > 0",
        (sid, bid),
    ).fetchone()


def _remove_reservation(conn, record_id, bid, position):
    """Delete a pending reservation and renumber the queue behind it."""
    conn.execute("DELETE FROM user_book WHERE RecordId = ?", (record_id,))
    conn.execute(
        "UPDATE user_book SET BookingState = BookingState - 1, UpdateTime = CURRENT_TIMESTAMP "
        "WHERE BookId = ? AND BorrowState = 0 AND BookingState > ?",
        (bid, position),
    )
    conn.execute(
        "UPDATE book SET NumBookinged = NumBookinged - 1, UpdateTime = CURRENT_TIMESTAMP WHERE BookId = ?",
        (bid,),
    )


class BorrowService:
    # ----- borrowing -------------------------------------------------------
    def borrow_book(self, student_id, book_id):
        # Authentication check: borrowing requires a logged-in user (PRD 4.1.2).
        if not auth_service.is_logged_in():
            return False, "Authentication required: please log in before borrowing books."
        sid, bid, error = _clean_ids(student_id, book_id)
        if error:
            return False, error
        if not auth_service.is_admin() and auth_service.actor() != sid:
            return False, "You can only borrow books with your own student ID."
        today = _today()
        try:
            with db_manager.transaction() as conn:
                user = _fetch_user(conn, sid)
                book = _fetch_book(conn, bid)
                # Duplicate borrowing check comes first so repeat borrows get the right message.
                held = _count(
                    conn,
                    "SELECT COUNT(*) AS c FROM user_book WHERE StudentId = ? AND BookId = ? AND BorrowState = 1",
                    (sid, bid),
                )
                if held >= MAX_COPIES_PER_USER:
                    raise BorrowError(
                        "This book has already been borrowed by the current user. "
                        "A user cannot borrow the same book twice."
                    )
                if int(book["NumStorage"]) <= 0 or int(book["NumCanBorrow"]) <= 0:
                    raise BorrowError("Insufficient stock: no copies of this book are available to borrow.")
                limit = BORROW_LIMIT_ADMIN if int(user["IsAdmin"] or 0) == 1 else BORROW_LIMIT_USER
                active = _count(
                    conn,
                    "SELECT COUNT(*) AS c FROM user_book WHERE StudentId = ? AND BorrowState = 1",
                    (sid,),
                )
                if active >= limit:
                    raise BorrowError(f"Borrowing limit reached: you may hold at most {limit} books at a time.")
                reservation = _pending_reservation(conn, sid, bid)
                if reservation is None and int(book["NumCanBorrow"]) <= int(book["NumBookinged"]):
                    raise BorrowError(
                        "All available copies are reserved for users waiting in the queue. "
                        "Please reserve this book instead."
                    )
                if reservation is not None:
                    _remove_reservation(conn, reservation["RecordId"], bid, reservation["BookingState"])
                conn.execute(
                    "INSERT INTO user_book (StudentId, BookId, BorrowTime, ReturnTime, BorrowState, BookingState) "
                    "VALUES (?, ?, ?, NULL, 1, 0)",
                    (sid, bid, today),
                )
                conn.execute(
                    "UPDATE book SET NumCanBorrow = NumCanBorrow - 1, UpdateTime = CURRENT_TIMESTAMP WHERE BookId = ?",
                    (bid,),
                )
                remaining = int(book["NumCanBorrow"]) - 1
                title = book["BookName"]
        except BorrowError as exc:
            return False, str(exc)
        except Exception as exc:
            log_error("borrow_book", f"{sid} {bid}: {exc}")
            return False, "Borrowing failed because of a system error. Please try again."
        due = _due_date(today)
        log_operation("borrow_book", sid, f"book_id={bid} borrowed due={due.isoformat()}")
        return True, (
            f"Borrow successful: '{title}' (ID: {bid}). Borrowed on {today}, "
            f"due date {due.isoformat()}. Remaining available copies: {remaining}."
        )

    # ----- returning -------------------------------------------------------
    def return_book(self, student_id, book_id):
        sid, bid, error = _clean_ids(student_id, book_id)
        if error:
            return False, error
        today = _today()
        try:
            with db_manager.transaction() as conn:
                loan = conn.execute(
                    "SELECT RecordId, BorrowTime FROM user_book "
                    "WHERE StudentId = ? AND BookId = ? AND BorrowState = 1 ORDER BY BorrowTime, RecordId LIMIT 1",
                    (sid, bid),
                ).fetchone()
                if loan is None:
                    raise BorrowError("No active loan of this book was found for this student ID.")
                book = _fetch_book(conn, bid)
                conn.execute(
                    "UPDATE user_book SET BorrowState = 0, ReturnTime = ?, UpdateTime = CURRENT_TIMESTAMP "
                    "WHERE RecordId = ?",
                    (today, loan["RecordId"]),
                )
                new_available = min(int(book["NumCanBorrow"]) + 1, int(book["NumStorage"]))
                conn.execute(
                    "UPDATE book SET NumCanBorrow = ?, UpdateTime = CURRENT_TIMESTAMP WHERE BookId = ?",
                    (new_available, bid),
                )
                head = conn.execute(
                    "SELECT StudentId, BookingState FROM user_book "
                    "WHERE BookId = ? AND BorrowState = 0 AND BookingState > 0 ORDER BY BookingState LIMIT 1",
                    (bid,),
                ).fetchone()
                overdue = date.today() > _due_date(loan["BorrowTime"])
                title = book["BookName"]
        except BorrowError as exc:
            return False, str(exc)
        except Exception as exc:
            log_error("return_book", f"{sid} {bid}: {exc}")
            return False, "Return failed because of a system error. Please try again."
        log_operation("return_book", sid, f"book_id={bid} returned={today}")
        message = (
            f"Return successful: '{title}' (ID: {bid}) returned on {today}. "
            f"Available copies: {new_available}."
        )
        if overdue:
            message += " Note: the book was returned after its due date."
        if head is not None:
            message += (
                f" Notice: student {head['StudentId']} is first in the reservation queue "
                f"(queue number {head['BookingState']})."
            )
        return True, message

    # ----- reservations ----------------------------------------------------
    def reserve_book(self, student_id, book_id):
        sid, bid, error = _clean_ids(student_id, book_id)
        if error:
            return False, error
        today = _today()
        try:
            with db_manager.transaction() as conn:
                _ensure_borrower(conn, sid)
                book = _fetch_book(conn, bid)
                if int(book["NumCanBorrow"]) > 0:
                    raise BorrowError("This book is currently available. Please borrow it instead of reserving it.")
                if _pending_reservation(conn, sid, bid) is not None:
                    raise BorrowError("You already have a pending reservation for this book.")
                if int(book["NumStorage"]) <= 0 or int(book["NumBookinged"]) >= int(book["NumStorage"]):
                    raise BorrowError("The reservation queue for this book is full (maximum equals the stock quantity).")
                position = int(book["NumBookinged"]) + 1
                conn.execute(
                    "INSERT INTO user_book (StudentId, BookId, BorrowTime, ReturnTime, BorrowState, BookingState) "
                    "VALUES (?, ?, ?, NULL, 0, ?)",
                    (sid, bid, today, position),
                )
                conn.execute(
                    "UPDATE book SET NumBookinged = ?, UpdateTime = CURRENT_TIMESTAMP WHERE BookId = ?",
                    (position, bid),
                )
                title = book["BookName"]
        except BorrowError as exc:
            return False, str(exc)
        except Exception as exc:
            log_error("reserve_book", f"{sid} {bid}: {exc}")
            return False, "Reservation failed because of a system error. Please try again."
        log_operation("reserve_book", sid, f"book_id={bid} queue={position}")
        return True, f"Reservation successful for '{title}' (ID: {bid}). Your queue number is {position}."

    def cancel_reservation(self, student_id, book_id):
        sid, bid, error = _clean_ids(student_id, book_id)
        if error:
            return False, error
        try:
            with db_manager.transaction() as conn:
                reservation = _pending_reservation(conn, sid, bid)
                if reservation is None:
                    raise BorrowError("No pending reservation was found for this student ID and book.")
                _remove_reservation(conn, reservation["RecordId"], bid, reservation["BookingState"])
        except BorrowError as exc:
            return False, str(exc)
        except Exception as exc:
            log_error("cancel_reservation", f"{sid} {bid}: {exc}")
            return False, "Cancellation failed because of a system error."
        log_operation("cancel_reservation", sid, f"book_id={bid}")
        return True, "Your reservation has been cancelled."

    # ----- queries ---------------------------------------------------------
    def get_user_records(self, student_id):
        """Return {'borrowed': [...], 'history': [...], 'reservations': [...]} or None on error."""
        sid = "" if student_id is None else str(student_id).strip()
        valid, _ = validator.validate_student_id(sid)
        if not valid:
            return None
        try:
            rows = db_manager.execute_query(
                "SELECT u.RecordId, u.StudentId, u.BookId, b.BookName, u.BorrowTime, u.ReturnTime, "
                "u.BorrowState, u.BookingState FROM user_book u LEFT JOIN book b ON b.BookId = u.BookId "
                "WHERE u.StudentId = ? ORDER BY u.BorrowTime DESC, u.RecordId DESC",
                (sid,),
            )
        except DatabaseError:
            return None
        borrowed, history, reservations = [], [], []
        for row in rows:
            if int(row["BorrowState"] or 0) == 1:
                borrowed.append(_annotate_loan(row))
            elif int(row["BookingState"] or 0) > 0:
                reservations.append(row)
            else:
                history.append(row)
        return {"borrowed": borrowed, "history": history, "reservations": reservations}

    def list_active_loans(self) -> list:
        try:
            rows = db_manager.execute_query(
                "SELECT u.RecordId, u.StudentId, u.BookId, b.BookName, u.BorrowTime FROM user_book u "
                "JOIN book b ON b.BookId = u.BookId WHERE u.BorrowState = 1 ORDER BY u.BorrowTime, u.RecordId"
            )
        except DatabaseError:
            return []
        return [_annotate_loan(row) for row in rows]

    def list_reservations(self) -> list:
        try:
            return db_manager.execute_query(
                "SELECT u.StudentId, u.BookId, b.BookName, u.BookingState AS QueueNumber FROM user_book u "
                "JOIN book b ON b.BookId = u.BookId WHERE u.BorrowState = 0 AND u.BookingState > 0 "
                "ORDER BY u.BookId, u.BookingState"
            )
        except DatabaseError:
            return []

    def count_active_loans(self, student_id) -> int:
        try:
            return int(
                db_manager.execute_query(
                    "SELECT COUNT(*) AS c FROM user_book WHERE StudentId = ? AND BorrowState = 1",
                    (str(student_id).strip(),),
                )[0]["c"]
            )
        except DatabaseError:
            return 0


borrow_service = BorrowService()
