"""Circulation service: borrowing, returning, reservations, and loan records."""
import sqlite3
from datetime import date, timedelta

from config.settings import LOAN_PERIOD_DAYS, MAX_BORROW_LIMIT
from services.auth_service import auth_service
from utils.database import (ACTIVE_LOAN_CONDITION, ACTIVE_RESERVATION_CONDITION,
                            BusinessRuleError, db_manager, fetch_one)
from utils.logger import log_error, log_operation
from utils.validators import validator


def today_str():
    return date.today().isoformat()


def due_date_for(borrow_time):
    """Return the due date (YYYY-MM-DD) for a borrow date, or None if unparseable."""
    try:
        start = date.fromisoformat(str(borrow_time)[:10])
    except ValueError:
        return None
    return (start + timedelta(days=LOAN_PERIOD_DAYS)).isoformat()


def loan_status(borrow_time):
    """BORROWED, or OVERDUE once the loan period has expired."""
    due = due_date_for(borrow_time)
    if due is None:
        return "BORROWED"
    return "OVERDUE" if today_str() > due else "BORROWED"


def annotate_records(rows):
    """Add due_date and status keys to user_book rows."""
    for row in rows:
        if int(row.get("BorrowState") or 0) == 1:
            row["due_date"] = due_date_for(row.get("BorrowTime"))
            row["status"] = loan_status(row.get("BorrowTime"))
        elif row.get("ReturnTime") is None and int(row.get("BookingState") or 0) > 0:
            row["due_date"] = None
            row["status"] = "RESERVED"
        else:
            row["due_date"] = None
            row["status"] = "RETURNED"
    return rows


class BorrowService:
    """Implements circulation business rules inside database transactions."""

    @staticmethod
    def _validate_ids(student_id, book_id):
        sid = "" if student_id is None else str(student_id).strip()
        bid = "" if book_id is None else str(book_id).strip()
        ok, msg = validator.validate_student_id(sid)
        if not ok:
            return False, msg, None, None
        ok, msg = validator.validate_book_id(bid)
        if not ok:
            return False, msg, None, None
        return True, "", sid, bid

    @staticmethod
    def _dequeue(conn, book_id, position):
        """Remove a reservation at `position`: shift later entries up and release the queue slot."""
        conn.execute(
            "UPDATE user_book SET BookingState = BookingState - 1, UpdateTime = CURRENT_TIMESTAMP "
            "WHERE BookId = ? AND BorrowState = 0 AND ReturnTime IS NULL AND BookingState > ?",
            (book_id, position),
        )
        conn.execute(
            "UPDATE book SET NumBookinged = NumBookinged - 1, UpdateTime = CURRENT_TIMESTAMP "
            "WHERE BookId = ?",
            (book_id,),
        )

    def borrow_book(self, student_id, book_id):
        """Borrow a book. Returns (success, message)."""
        current = auth_service.current_user
        if current is None:
            return False, "Please log in before borrowing books."
        raw_sid = "" if student_id is None else str(student_id).strip()
        if not auth_service.is_admin() and raw_sid != current["StudentId"]:
            return False, "You can only borrow books for your own account."
        ok, msg, sid, bid = self._validate_ids(student_id, book_id)
        if not ok:
            return False, msg
        try:
            with db_manager.transaction() as conn:
                user = fetch_one(conn, "SELECT StudentId FROM user WHERE StudentId = ?", (sid,))
                if user is None:
                    raise BusinessRuleError("Student ID not found.")
                book = fetch_one(conn, "SELECT * FROM book WHERE BookId = ?", (bid,))
                if book is None:
                    raise BusinessRuleError(f"Book ID {bid} not found.")
                duplicate = fetch_one(
                    conn,
                    f"SELECT BorrowTime FROM user_book WHERE StudentId = ? AND BookId = ? "
                    f"AND {ACTIVE_LOAN_CONDITION}",
                    (sid, bid),
                )
                if duplicate is not None:
                    raise BusinessRuleError(
                        f"You already have '{book['BookName']}' on loan "
                        f"(due {due_date_for(duplicate['BorrowTime'])})."
                    )
                count_row = fetch_one(
                    conn,
                    f"SELECT COUNT(*) AS cnt FROM user_book WHERE StudentId = ? AND {ACTIVE_LOAN_CONDITION}",
                    (sid,),
                )
                if count_row["cnt"] >= MAX_BORROW_LIMIT:
                    raise BusinessRuleError(
                        f"Borrowing limit reached: you may hold at most {MAX_BORROW_LIMIT} books. "
                        f"Return a book first."
                    )
                pending = fetch_one(
                    conn,
                    f"SELECT * FROM user_book WHERE StudentId = ? AND BookId = ? "
                    f"AND {ACTIVE_RESERVATION_CONDITION}",
                    (sid, bid),
                )
                if book["NumCanBorrow"] <= 0:
                    raise BusinessRuleError(
                        f"Insufficient stock: '{book['BookName']}' has no copies available. "
                        f"You can reserve it instead."
                    )
                if book["NumBookinged"] >= book["NumCanBorrow"] and (
                        pending is None or pending["BookingState"] != 1):
                    raise BusinessRuleError(
                        "The available copies are held for readers ahead of you in the reservation "
                        "queue. Please reserve the book instead."
                    )
                today = today_str()
                if pending is not None:
                    # Convert the user's reservation into a loan and release the queue slot.
                    conn.execute(
                        "UPDATE user_book SET BorrowState = 1, BookingState = 0, BorrowTime = ?, "
                        "ReturnTime = NULL, UpdateTime = CURRENT_TIMESTAMP WHERE id = ?",
                        (today, pending["id"]),
                    )
                    self._dequeue(conn, bid, pending["BookingState"])
                else:
                    conn.execute(
                        "INSERT INTO user_book (StudentId, BookId, BorrowTime, ReturnTime, "
                        "BorrowState, BookingState) VALUES (?, ?, ?, NULL, 1, 0)",
                        (sid, bid, today),
                    )
                conn.execute(
                    "UPDATE book SET NumCanBorrow = NumCanBorrow - 1, UpdateTime = CURRENT_TIMESTAMP "
                    "WHERE BookId = ?",
                    (bid,),
                )
                due = due_date_for(today)
        except BusinessRuleError as exc:
            return False, str(exc)
        except sqlite3.Error as exc:
            log_error("BORROW", str(exc))
            return False, "Borrow failed due to a database error. Please try again."
        log_operation("BORROW", sid, f"book={bid}")
        return True, (f"Borrow successful! '{book['BookName']}' (ID: {bid}) borrowed on {today}. "
                      f"Due date: {due}.")

    def return_book(self, student_id, book_id):
        """Return a borrowed book. Returns (success, message)."""
        ok, msg, sid, bid = self._validate_ids(student_id, book_id)
        if not ok:
            return False, msg
        try:
            with db_manager.transaction() as conn:
                loan = fetch_one(
                    conn,
                    f"SELECT * FROM user_book WHERE StudentId = ? AND BookId = ? AND {ACTIVE_LOAN_CONDITION}",
                    (sid, bid),
                )
                if loan is None:
                    raise BusinessRuleError("You do not have this book on loan.")
                book = fetch_one(conn, "SELECT * FROM book WHERE BookId = ?", (bid,))
                today = today_str()
                conn.execute(
                    "UPDATE user_book SET BorrowState = 0, ReturnTime = ?, "
                    "UpdateTime = CURRENT_TIMESTAMP WHERE id = ?",
                    (today, loan["id"]),
                )
                conn.execute(
                    "UPDATE book SET NumCanBorrow = NumCanBorrow + 1, UpdateTime = CURRENT_TIMESTAMP "
                    "WHERE BookId = ?",
                    (bid,),
                )
                head = fetch_one(
                    conn,
                    "SELECT ub.StudentId, u.Name FROM user_book ub JOIN user u ON u.StudentId = ub.StudentId "
                    "WHERE ub.BookId = ? AND ub.BorrowState = 0 AND ub.ReturnTime IS NULL "
                    "AND ub.BookingState > 0 ORDER BY ub.BookingState LIMIT 1",
                    (bid,),
                )
                borrowed_on = date.fromisoformat(str(loan["BorrowTime"])[:10])
                days_out = (date.today() - borrowed_on).days
        except BusinessRuleError as exc:
            return False, str(exc)
        except sqlite3.Error as exc:
            log_error("RETURN", str(exc))
            return False, "Return failed due to a database error. Please try again."

        message = f"Book returned successfully. Return date: {today}. '{book['BookName']}' is back in stock."
        if days_out > LOAN_PERIOD_DAYS:
            message += f" Note: returned {days_out - LOAN_PERIOD_DAYS} day(s) after the due date."
        if head is not None:
            message += (f" Reservation queue: {head['Name']} ({head['StudentId']}) is next in line "
                        f"and has been notified.")
            log_operation("NOTIFY", head["StudentId"], f"book {bid} available for reservation holder")
        log_operation("RETURN", sid, f"book={bid}")
        return True, message

    def reserve_book(self, student_id, book_id):
        """Join the reservation queue for an out-of-stock book. Returns (success, message with queue number)."""
        ok, msg, sid, bid = self._validate_ids(student_id, book_id)
        if not ok:
            return False, msg
        try:
            with db_manager.transaction() as conn:
                user = fetch_one(conn, "SELECT StudentId FROM user WHERE StudentId = ?", (sid,))
                if user is None:
                    raise BusinessRuleError("Student ID not found.")
                book = fetch_one(conn, "SELECT * FROM book WHERE BookId = ?", (bid,))
                if book is None:
                    raise BusinessRuleError(f"Book ID {bid} not found.")
                loan = fetch_one(
                    conn,
                    f"SELECT id FROM user_book WHERE StudentId = ? AND BookId = ? AND {ACTIVE_LOAN_CONDITION}",
                    (sid, bid),
                )
                if loan is not None:
                    raise BusinessRuleError("You already have this book on loan.")
                pending = fetch_one(
                    conn,
                    f"SELECT BookingState FROM user_book WHERE StudentId = ? AND BookId = ? "
                    f"AND {ACTIVE_RESERVATION_CONDITION}",
                    (sid, bid),
                )
                if pending is not None:
                    raise BusinessRuleError(
                        f"You are already in the reservation queue (queue number {pending['BookingState']})."
                    )
                if book["NumCanBorrow"] > 0:
                    raise BusinessRuleError("Copies are currently available. Please borrow the book directly.")
                if book["NumBookinged"] >= book["NumStorage"]:
                    raise BusinessRuleError("The reservation queue is full for this book.")
                max_row = fetch_one(
                    conn,
                    "SELECT COALESCE(MAX(BookingState), 0) AS mx FROM user_book WHERE BookId = ? "
                    "AND BorrowState = 0 AND ReturnTime IS NULL",
                    (bid,),
                )
                position = int(max_row["mx"]) + 1
                today = today_str()
                conn.execute(
                    "INSERT INTO user_book (StudentId, BookId, BorrowTime, ReturnTime, BorrowState, "
                    "BookingState) VALUES (?, ?, ?, NULL, 0, ?)",
                    (sid, bid, today, position),
                )
                conn.execute(
                    "UPDATE book SET NumBookinged = NumBookinged + 1, UpdateTime = CURRENT_TIMESTAMP "
                    "WHERE BookId = ?",
                    (bid,),
                )
        except BusinessRuleError as exc:
            return False, str(exc)
        except sqlite3.Error as exc:
            log_error("RESERVE", str(exc))
            return False, "Reservation failed due to a database error. Please try again."
        log_operation("RESERVE", sid, f"book={bid} queue={position}")
        return True, (f"Reservation successful! You are queue number {position} for "
                      f"'{book['BookName']}' (ID: {bid}).")

    def cancel_reservation(self, student_id, book_id):
        """Cancel an active reservation. Returns (success, message)."""
        ok, msg, sid, bid = self._validate_ids(student_id, book_id)
        if not ok:
            return False, msg
        try:
            with db_manager.transaction() as conn:
                pending = fetch_one(
                    conn,
                    f"SELECT * FROM user_book WHERE StudentId = ? AND BookId = ? "
                    f"AND {ACTIVE_RESERVATION_CONDITION}",
                    (sid, bid),
                )
                if pending is None:
                    raise BusinessRuleError("You have no active reservation for this book.")
                conn.execute("DELETE FROM user_book WHERE id = ?", (pending["id"],))
                self._dequeue(conn, bid, pending["BookingState"])
        except BusinessRuleError as exc:
            return False, str(exc)
        except sqlite3.Error as exc:
            log_error("CANCEL_RESERVATION", str(exc))
            return False, "Cancellation failed due to a database error."
        log_operation("CANCEL_RESERVATION", sid, f"book={bid}")
        return True, f"Reservation for book {bid} cancelled."

    def get_user_records(self, student_id):
        """Return {'current': [...], 'reservations': [...], 'history': [...]} for a user."""
        sid = "" if student_id is None else str(student_id).strip()
        rows = db_manager.execute_query(
            "SELECT ub.id, ub.StudentId, ub.BookId, b.BookName, ub.BorrowTime, ub.ReturnTime, "
            "ub.BorrowState, ub.BookingState FROM user_book ub "
            "JOIN book b ON b.BookId = ub.BookId WHERE ub.StudentId = ? "
            "ORDER BY ub.BorrowTime DESC, ub.id DESC",
            (sid,),
        )
        annotate_records(rows)
        return {
            "current": [r for r in rows if r["status"] in ("BORROWED", "OVERDUE")],
            "reservations": [r for r in rows if r["status"] == "RESERVED"],
            "history": [r for r in rows if r["status"] == "RETURNED"],
        }


borrow_service = BorrowService()
