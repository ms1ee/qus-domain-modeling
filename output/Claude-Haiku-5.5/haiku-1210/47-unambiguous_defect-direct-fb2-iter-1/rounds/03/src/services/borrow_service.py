"""Circulation service: borrowing, returning, reservations and loan queries."""

import datetime
import sqlite3

from config.settings import BORROW_LIMITS, LOAN_PERIOD_DAYS
from services.auth_service import auth_service
from services.reservation_queue import pop_first_reservation, remove_reservation_in_tx
from utils.database import db_manager
from utils.errors import BusinessError, DatabaseError, safe_result
from utils.logger import log_operation, log_system_event
from utils.validators import validator

_DB_ERRORS = (DatabaseError, sqlite3.Error)


def _today():
    return datetime.date.today()


def _due_date(borrow_time):
    return datetime.date.fromisoformat(str(borrow_time)[:10]) + datetime.timedelta(days=LOAN_PERIOD_DAYS)


def _annotate(row):
    """Return a dict copy of a loan row with DueDate and Overdue fields added."""
    item = dict(row)
    try:
        due = _due_date(row["BorrowTime"])
        item["DueDate"] = due.isoformat()
        item["Overdue"] = "Yes" if int(row["BorrowState"] or 0) == 1 and _today() > due else "No"
    except (ValueError, TypeError):
        item["DueDate"] = "-"
        item["Overdue"] = "-"
    return item


class BorrowService:
    """Circulation rules for borrow, return and reservation."""

    @staticmethod
    def _normalize(student_id, book_id):
        sid = validator.clean(student_id)
        bid = validator.clean(book_id)
        if not sid:
            raise BusinessError("Student ID is required.")
        if not bid:
            raise BusinessError("Book ID is required.")
        return sid, bid

    @staticmethod
    def _verify_identity(sid):
        """Only a logged-in user may borrow; regular users only for their own account."""
        current = auth_service.current_user
        if current is None:
            raise BusinessError("Authentication required: please log in before borrowing books.")
        if not auth_service.is_admin_user and current["StudentId"] != sid:
            raise BusinessError("You can only borrow books for your own account.")

    @staticmethod
    def _require_user(tx, sid):
        user = tx.query_one("SELECT * FROM user WHERE StudentId = ?", (sid,))
        if user is None:
            raise BusinessError(f"Identity verification failed: student ID '{sid}' is not registered.")
        return user

    @staticmethod
    def _require_book(tx, bid):
        book = tx.query_one("SELECT * FROM book WHERE BookId = ?", (bid,))
        if book is None:
            raise BusinessError(f"Book ID '{bid}' does not exist.")
        return book

    @staticmethod
    def _find_record(tx, sid, bid):
        return tx.query_one("SELECT * FROM user_book WHERE StudentId = ? AND BookId = ?", (sid, bid))

    @staticmethod
    def _limit_for(user_row):
        return BORROW_LIMITS["admin"] if int(user_row.get("IsAdmin") or 0) == 1 else BORROW_LIMITS["user"]

    @safe_result
    def borrow_book(self, student_id, book_id):
        sid, bid = self._normalize(student_id, book_id)
        self._verify_identity(sid)
        with db_manager.transaction() as tx:
            user = self._require_user(tx, sid)
            book = self._require_book(tx, bid)
            record = self._find_record(tx, sid, bid)
            if record is not None and int(record["BorrowState"] or 0) == 1:
                raise BusinessError(
                    f"Duplicate borrow: you already have '{book['BookName']}' on loan "
                    f"(due {_due_date(record['BorrowTime'])}). Return it before borrowing again."
                )
            if record is not None and int(record["BookingState"] or 0) > 0:
                # Collecting a book you reserved cancels your place in the queue.
                remove_reservation_in_tx(tx, sid, bid)
                record = self._find_record(tx, sid, bid)
                book = self._require_book(tx, bid)
            active = tx.query_one(
                "SELECT COUNT(*) AS total FROM user_book WHERE StudentId = ? AND BorrowState = 1",
                (sid,),
            )["total"]
            limit = self._limit_for(user)
            if active >= limit:
                raise BusinessError(
                    f"Borrowing limit reached: {active} of {limit} allowed books are on loan. "
                    "Return a book before borrowing another."
                )
            if int(book["NumCanBorrow"] or 0) <= 0:
                raise BusinessError(
                    f"Insufficient stock: no copies of '{book['BookName']}' are available. "
                    "You can reserve it instead."
                )
            updated = tx.execute(
                "UPDATE book SET NumCanBorrow = NumCanBorrow - 1, UpdateTime = CURRENT_TIMESTAMP "
                "WHERE BookId = ? AND NumCanBorrow > 0",
                (bid,),
            )
            if updated != 1:
                raise BusinessError("Insufficient stock: the last copy was just taken. Please try again.")
            today = _today().isoformat()
            if record is None:
                tx.execute(
                    "INSERT INTO user_book (StudentId, BookId, BorrowTime, ReturnTime, BorrowState, BookingState) "
                    "VALUES (?, ?, ?, NULL, 1, 0)",
                    (sid, bid, today),
                )
            else:
                tx.execute(
                    "UPDATE user_book SET BorrowTime = ?, ReturnTime = NULL, BorrowState = 1, "
                    "BookingState = 0, UpdateTime = CURRENT_TIMESTAMP WHERE StudentId = ? AND BookId = ?",
                    (today, sid, bid),
                )
            title = book["BookName"]
        due = _today() + datetime.timedelta(days=LOAN_PERIOD_DAYS)
        log_operation("BORROW", sid, f"book {bid} borrowed; due {due.isoformat()}")
        return (f"Borrow successful: '{title}' (ID {bid}) is on loan to {sid}. "
                f"Due date: {due.isoformat()}.")

    @safe_result
    def return_book(self, student_id, book_id):
        sid, bid = self._normalize(student_id, book_id)
        with db_manager.transaction() as tx:
            self._require_user(tx, sid)
            book = self._require_book(tx, bid)
            record = self._find_record(tx, sid, bid)
            if record is None or int(record["BorrowState"] or 0) != 1:
                raise BusinessError(f"No active loan of '{book['BookName']}' was found for {sid}.")
            return_date = _today()
            tx.execute(
                "UPDATE user_book SET BorrowState = 0, ReturnTime = ?, UpdateTime = CURRENT_TIMESTAMP "
                "WHERE StudentId = ? AND BookId = ?",
                (return_date.isoformat(), sid, bid),
            )
            tx.execute(
                "UPDATE book SET NumCanBorrow = CASE WHEN NumCanBorrow + 1 > NumStorage "
                "THEN NumStorage ELSE NumCanBorrow + 1 END, UpdateTime = CURRENT_TIMESTAMP "
                "WHERE BookId = ?",
                (bid,),
            )
            notified = pop_first_reservation(tx, bid)
            title = book["BookName"]
            due = _due_date(record["BorrowTime"])
        late_days = (return_date - due).days
        message = f"Return successful: '{title}' returned on {return_date.isoformat()}."
        if late_days > 0:
            message += f" The loan was overdue by {late_days} day(s)."
        if notified is not None:
            next_sid = notified["StudentId"]
            message += (f" Reservation queue: student {next_sid} (first in queue) has been notified "
                        "that the book is available.")
            log_system_event("RESERVATION_NOTIFY", f"student {next_sid} notified for book {bid}")
        log_operation("RETURN", sid, f"book {bid} returned on {return_date.isoformat()}")
        return message

    @safe_result
    def reserve_book(self, student_id, book_id):
        sid, bid = self._normalize(student_id, book_id)
        with db_manager.transaction() as tx:
            self._require_user(tx, sid)
            book = self._require_book(tx, bid)
            record = self._find_record(tx, sid, bid)
            if record is not None and int(record["BorrowState"] or 0) == 1:
                raise BusinessError("You already have this book on loan; a reservation is not needed.")
            if record is not None and int(record["BookingState"] or 0) > 0:
                raise BusinessError(
                    f"You are already in the reservation queue for this book "
                    f"(queue number {record['BookingState']})."
                )
            if int(book["NumCanBorrow"] or 0) > 0:
                raise BusinessError("Copies are available now, so reservation is not needed. Borrow the book directly.")
            queued = int(book["NumBookinged"] or 0)
            stock = int(book["NumStorage"] or 0)
            if queued >= stock:
                raise BusinessError("The reservation queue is full (reservations cannot exceed the stock quantity).")
            position = queued + 1
            tx.execute(
                "UPDATE book SET NumBookinged = NumBookinged + 1, UpdateTime = CURRENT_TIMESTAMP WHERE BookId = ?",
                (bid,),
            )
            today = _today().isoformat()
            if record is None:
                tx.execute(
                    "INSERT INTO user_book (StudentId, BookId, BorrowTime, ReturnTime, BorrowState, BookingState) "
                    "VALUES (?, ?, ?, NULL, 0, ?)",
                    (sid, bid, today, position),
                )
            else:
                tx.execute(
                    "UPDATE user_book SET BorrowTime = ?, ReturnTime = NULL, BorrowState = 0, "
                    "BookingState = ?, UpdateTime = CURRENT_TIMESTAMP WHERE StudentId = ? AND BookId = ?",
                    (today, position, sid, bid),
                )
            title = book["BookName"]
        log_operation("RESERVE", sid, f"book {bid} reserved at queue {position}")
        return (f"Reservation successful: '{title}' is reserved for {sid}. "
                f"Your queue number is {position}.")

    @safe_result
    def cancel_reservation(self, student_id, book_id):
        sid, bid = self._normalize(student_id, book_id)
        with db_manager.transaction() as tx:
            self._require_user(tx, sid)
            book = self._require_book(tx, bid)
            record = self._find_record(tx, sid, bid)
            if record is None or int(record["BookingState"] or 0) <= 0:
                raise BusinessError("You have no reservation for this book.")
            remove_reservation_in_tx(tx, sid, bid)
            title = book["BookName"]
        log_operation("RESERVE_CANCEL", sid, f"book {bid} reservation cancelled")
        return f"Reservation for '{title}' has been cancelled. Queue positions were updated."

    def get_user_circulation(self, student_id):
        """Return {'borrowed': [...], 'reservations': [...], 'history': [...]} for a student."""
        result = {"borrowed": [], "reservations": [], "history": []}
        sid = validator.clean(student_id)
        if not sid:
            return result
        try:
            rows = db_manager.execute_query(
                "SELECT ub.*, b.BookName, b.Auth FROM user_book ub "
                "JOIN book b ON b.BookId = ub.BookId WHERE ub.StudentId = ? "
                "ORDER BY ub.BorrowTime DESC, ub.BookId",
                (sid,),
            )
        except _DB_ERRORS:
            return result
        for row in rows:
            item = _annotate(row)
            if int(row["BorrowState"] or 0) == 1:
                result["borrowed"].append(item)
            elif int(row["BookingState"] or 0) > 0:
                result["reservations"].append(item)
            elif row["ReturnTime"]:
                result["history"].append(item)
        result["reservations"].sort(key=lambda r: int(r["BookingState"]))
        return result

    def list_active_loans(self):
        try:
            rows = db_manager.execute_query(
                "SELECT ub.*, b.BookName, u.Name FROM user_book ub "
                "JOIN book b ON b.BookId = ub.BookId JOIN user u ON u.StudentId = ub.StudentId "
                "WHERE ub.BorrowState = 1 ORDER BY ub.BorrowTime, ub.StudentId"
            )
        except _DB_ERRORS:
            return []
        return [_annotate(r) for r in rows]

    def list_reservations(self):
        try:
            rows = db_manager.execute_query(
                "SELECT ub.*, b.BookName, u.Name FROM user_book ub "
                "JOIN book b ON b.BookId = ub.BookId JOIN user u ON u.StudentId = ub.StudentId "
                "WHERE ub.BookingState > 0 ORDER BY ub.BookId, ub.BookingState"
            )
        except _DB_ERRORS:
            return []
        return [dict(r) for r in rows]


borrow_service = BorrowService()
