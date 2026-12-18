"""Circulation service: borrowing, returning, reserving, and reservation queues."""

import sqlite3
from datetime import date, datetime, timedelta

from config import settings
from models.loan import Loan
from services.auth_service import auth_service
from services.book_service import book_service
from services.user_service import user_service
from utils.database import RuleViolation, db_manager, query_on, remove_from_queue, update_on
from utils.logger import log_error, log_operation

DB_ERROR_MESSAGE = "A database error occurred. Please try again later."


def _clean(value) -> str:
    return "" if value is None else str(value).strip()


def parse_date(text):
    """Parse a YYYY-MM-DD string; return a date or None."""
    try:
        return datetime.strptime(str(text), "%Y-%m-%d").date()
    except (TypeError, ValueError):
        return None


def loan_due_date(borrow_time):
    """Return the due date of a loan (borrow date + loan period) or None."""
    start = parse_date(borrow_time)
    if start is None:
        return None
    return start + timedelta(days=settings.LOAN_PERIOD_DAYS)


def is_loan_overdue(borrow_time) -> bool:
    due = loan_due_date(borrow_time)
    return due is not None and date.today() > due


class BorrowService:
    """Business rules for circulation. Access requires a logged-in user."""

    def __init__(self, db=None):
        self.db = db or db_manager

    # ----- helpers ---------------------------------------------------------

    def _resolve(self, student_id, book_id):
        """Check login, ownership, and existence. Returns ((sid, bid), message)."""
        sid = _clean(student_id)
        bid = _clean(book_id)
        current = auth_service.current_user
        if current is None:
            return None, "Authentication required. Please log in first."
        if not current.is_admin and current.student_id != sid:
            return None, "Access denied: you can only manage your own circulation records."
        if not sid or not bid:
            return None, "Student ID and book ID are required."
        if user_service.get_user_by_id(sid) is None:
            return None, "User not found."
        if book_service.get_book_by_id(bid) is None:
            return None, "Book not found."
        return (sid, bid), ""

    def _fetch_record(self, conn, sid, bid):
        rows = query_on(conn, "SELECT * FROM user_book WHERE StudentId = ? AND BookId = ?", (sid, bid))
        return rows[0] if rows else None

    def _book_row(self, conn, bid):
        rows = query_on(conn, "SELECT * FROM book WHERE BookId = ?", (bid,))
        if not rows:
            raise RuleViolation("Book not found.")
        return rows[0]

    # ----- borrowing -------------------------------------------------------

    def borrow_book(self, student_id, book_id):
        resolved, message = self._resolve(student_id, book_id)
        if resolved is None:
            return False, message
        sid, bid = resolved
        today = date.today().isoformat()
        try:
            with self.db.transaction() as conn:
                user_rows = query_on(conn, "SELECT IsAdmin FROM user WHERE StudentId = ?", (sid,))
                if not user_rows:
                    raise RuleViolation("User not found.")
                book = self._book_row(conn, bid)
                title = book["BookName"]
                existing = self._fetch_record(conn, sid, bid)
                if existing and existing["BorrowState"]:
                    raise RuleViolation("You have already borrowed this book and have not returned it yet.")

                limit = settings.MAX_BORROW_ADMIN if user_rows[0]["IsAdmin"] else settings.MAX_BORROW_USER
                held = query_on(
                    conn, "SELECT COUNT(*) AS c FROM user_book WHERE StudentId = ? AND BorrowState = 1", (sid,)
                )[0]["c"]
                if held >= limit:
                    raise RuleViolation(
                        f"Borrowing limit reached: you may hold at most {limit} books at a time. "
                        "Return a book before borrowing another."
                    )

                available = min(int(book["NumCanBorrow"] or 0), int(book["NumStorage"] or 0))
                if available <= 0:
                    raise RuleViolation(
                        "Insufficient stock: this book is currently out of stock. You may reserve it instead."
                    )
                position = int(existing["BookingState"] or 0) if existing else 0
                queued = int(book["NumBookinged"] or 0)
                if position > 0:
                    if available < position:
                        raise RuleViolation(
                            f"Your reservation is #{position} in the queue; the book is not yet available for you."
                        )
                elif queued >= available:
                    raise RuleViolation(
                        "All available copies are reserved for users in the queue. Please reserve the book instead."
                    )

                if position > 0:
                    remove_from_queue(conn, bid, position)
                if existing:
                    update_on(
                        conn,
                        "UPDATE user_book SET BorrowState = 1, BorrowTime = ?, ReturnTime = NULL, "
                        "BookingState = 0, UpdateTime = CURRENT_TIMESTAMP WHERE StudentId = ? AND BookId = ?",
                        (today, sid, bid),
                    )
                else:
                    update_on(
                        conn,
                        "INSERT INTO user_book (StudentId, BookId, BorrowTime, ReturnTime, BorrowState, BookingState) "
                        "VALUES (?, ?, ?, NULL, 1, 0)",
                        (sid, bid, today),
                    )
                update_on(
                    conn,
                    "UPDATE book SET NumStorage = NumStorage - 1, NumCanBorrow = NumCanBorrow - 1, "
                    "UpdateTime = CURRENT_TIMESTAMP WHERE BookId = ?",
                    (bid,),
                )
        except RuleViolation as exc:
            return False, str(exc)
        except sqlite3.Error as exc:
            log_error("borrow book", f"{sid} {bid}: {exc}")
            return False, DB_ERROR_MESSAGE
        due = loan_due_date(today)
        log_operation("borrow book", sid, f"book_id={bid}")
        return True, (
            f"Borrow successful! '{title}' ({bid}) borrowed on {today}. "
            f"Please return it by {due.isoformat()} ({settings.LOAN_PERIOD_DAYS}-day loan period)."
        )

    def return_book(self, student_id, book_id):
        resolved, message = self._resolve(student_id, book_id)
        if resolved is None:
            return False, message
        sid, bid = resolved
        today = date.today().isoformat()
        try:
            with self.db.transaction() as conn:
                record = self._fetch_record(conn, sid, bid)
                if record is None or not record["BorrowState"]:
                    raise RuleViolation("This book is not currently borrowed by this user.")
                borrow_time = record["BorrowTime"]
                update_on(
                    conn,
                    "UPDATE user_book SET BorrowState = 0, ReturnTime = ?, UpdateTime = CURRENT_TIMESTAMP "
                    "WHERE StudentId = ? AND BookId = ?",
                    (today, sid, bid),
                )
                update_on(
                    conn,
                    "UPDATE book SET NumStorage = NumStorage + 1, NumCanBorrow = NumCanBorrow + 1, "
                    "UpdateTime = CURRENT_TIMESTAMP WHERE BookId = ?",
                    (bid,),
                )
                title = self._book_row(conn, bid)["BookName"]
                next_rows = query_on(
                    conn,
                    "SELECT StudentId FROM user_book WHERE BookId = ? AND BookingState > 0 "
                    "AND BorrowState = 0 ORDER BY BookingState LIMIT 1",
                    (bid,),
                )
        except RuleViolation as exc:
            return False, str(exc)
        except sqlite3.Error as exc:
            log_error("return book", f"{sid} {bid}: {exc}")
            return False, DB_ERROR_MESSAGE
        message = f"Return successful! '{title}' ({bid}) returned on {today}."
        start = parse_date(borrow_time)
        if start is not None:
            overdue_days = (date.today() - start).days - settings.LOAN_PERIOD_DAYS
            if overdue_days > 0:
                message += f" The loan was overdue by {overdue_days} day(s)."
        if next_rows:
            message += (
                f" Reservation notice: student {next_rows[0]['StudentId']} is first in the "
                "queue for this book and can now borrow it."
            )
        log_operation("return book", sid, f"book_id={bid}")
        return True, message

    def reserve_book(self, student_id, book_id):
        resolved, message = self._resolve(student_id, book_id)
        if resolved is None:
            return False, message
        sid, bid = resolved
        today = date.today().isoformat()
        try:
            with self.db.transaction() as conn:
                book = self._book_row(conn, bid)
                title = book["BookName"]
                existing = self._fetch_record(conn, sid, bid)
                if existing and existing["BorrowState"]:
                    raise RuleViolation("You currently have this book on loan, so there is no need to reserve it.")
                if existing and existing["BookingState"]:
                    raise RuleViolation(
                        f"You are already in the reservation queue (queue number {existing['BookingState']})."
                    )
                if int(book["NumCanBorrow"] or 0) > 0:
                    raise RuleViolation("This book is currently available. Please borrow it directly.")
                loans = query_on(
                    conn, "SELECT COUNT(*) AS c FROM user_book WHERE BookId = ? AND BorrowState = 1", (bid,)
                )[0]["c"]
                total_copies = int(book["NumStorage"] or 0) + int(loans)
                queued = int(book["NumBookinged"] or 0)
                if queued >= total_copies:
                    raise RuleViolation("The reservation queue for this book is full.")
                position = queued + 1
                if existing:
                    update_on(
                        conn,
                        "UPDATE user_book SET BookingState = ?, BorrowState = 0, UpdateTime = CURRENT_TIMESTAMP "
                        "WHERE StudentId = ? AND BookId = ?",
                        (position, sid, bid),
                    )
                else:
                    update_on(
                        conn,
                        "INSERT INTO user_book (StudentId, BookId, BorrowTime, ReturnTime, BorrowState, BookingState) "
                        "VALUES (?, ?, ?, NULL, 0, ?)",
                        (sid, bid, today, position),
                    )
                update_on(
                    conn,
                    "UPDATE book SET NumBookinged = NumBookinged + 1, UpdateTime = CURRENT_TIMESTAMP WHERE BookId = ?",
                    (bid,),
                )
        except RuleViolation as exc:
            return False, str(exc)
        except sqlite3.Error as exc:
            log_error("reserve book", f"{sid} {bid}: {exc}")
            return False, DB_ERROR_MESSAGE
        log_operation("reserve book", sid, f"book_id={bid}, queue={position}")
        return True, (
            f"Reservation successful! '{title}' ({bid}) is reserved for you. "
            f"Your queue number is {position}."
        )

    def cancel_reservation(self, student_id, book_id):
        resolved, message = self._resolve(student_id, book_id)
        if resolved is None:
            return False, message
        sid, bid = resolved
        try:
            with self.db.transaction() as conn:
                record = self._fetch_record(conn, sid, bid)
                if record is None or record["BorrowState"] or not record["BookingState"]:
                    raise RuleViolation("You do not have an active reservation for this book.")
                position = int(record["BookingState"])
                update_on(
                    conn,
                    "UPDATE user_book SET BookingState = 0, UpdateTime = CURRENT_TIMESTAMP "
                    "WHERE StudentId = ? AND BookId = ?",
                    (sid, bid),
                )
                remove_from_queue(conn, bid, position)
        except RuleViolation as exc:
            return False, str(exc)
        except sqlite3.Error as exc:
            log_error("cancel reservation", f"{sid} {bid}: {exc}")
            return False, DB_ERROR_MESSAGE
        log_operation("cancel reservation", sid, f"book_id={bid}")
        return True, f"Reservation for book '{bid}' has been cancelled."

    # ----- queries ---------------------------------------------------------

    def get_loan_record(self, student_id, book_id):
        rows = self.db.execute_query(
            "SELECT * FROM user_book WHERE StudentId = ? AND BookId = ?",
            (_clean(student_id), _clean(book_id)),
        )
        return Loan.from_row(rows[0]) if rows else None

    def get_user_circulation(self, student_id) -> dict:
        sid = _clean(student_id)
        rows = self.db.execute_query(
            "SELECT ub.StudentId, ub.BookId, ub.BorrowTime, ub.ReturnTime, ub.BorrowState, "
            "ub.BookingState, b.BookName AS BookName FROM user_book ub "
            "JOIN book b ON b.BookId = ub.BookId WHERE ub.StudentId = ? "
            "ORDER BY ub.BorrowTime DESC, ub.BookId",
            (sid,),
        )
        result = {"current": [], "reservations": [], "history": []}
        for row in rows:
            due = loan_due_date(row["BorrowTime"])
            row["due_date"] = due.isoformat() if due else ""
            row["overdue"] = bool(row["BorrowState"]) and is_loan_overdue(row["BorrowTime"])
            if row["BorrowState"]:
                result["current"].append(row)
            elif row["BookingState"]:
                result["reservations"].append(row)
            else:
                result["history"].append(row)
        return result

    def get_active_loans(self) -> list:
        rows = self.db.execute_query(
            "SELECT ub.StudentId, ub.BookId, ub.BorrowTime, b.BookName AS BookName, u.Name AS UserName "
            "FROM user_book ub JOIN book b ON b.BookId = ub.BookId "
            "JOIN user u ON u.StudentId = ub.StudentId "
            "WHERE ub.BorrowState = 1 ORDER BY ub.BorrowTime, ub.StudentId"
        )
        for row in rows:
            due = loan_due_date(row["BorrowTime"])
            row["due_date"] = due.isoformat() if due else ""
            row["overdue"] = is_loan_overdue(row["BorrowTime"])
        return rows

    def get_reservation_queue(self) -> list:
        return self.db.execute_query(
            "SELECT ub.StudentId, ub.BookId, ub.BookingState, b.BookName AS BookName, u.Name AS UserName "
            "FROM user_book ub JOIN book b ON b.BookId = ub.BookId "
            "JOIN user u ON u.StudentId = ub.StudentId "
            "WHERE ub.BookingState > 0 AND ub.BorrowState = 0 ORDER BY ub.BookId, ub.BookingState"
        )

    def count_active_loans(self) -> int:
        rows = self.db.execute_query("SELECT COUNT(*) AS c FROM user_book WHERE BorrowState = 1")
        return int(rows[0]["c"]) if rows else 0

    def count_reservations(self) -> int:
        rows = self.db.execute_query(
            "SELECT COUNT(*) AS c FROM user_book WHERE BookingState > 0 AND BorrowState = 0"
        )
        return int(rows[0]["c"]) if rows else 0


borrow_service = BorrowService()
