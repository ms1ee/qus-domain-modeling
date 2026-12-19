"""Circulation service: borrowing, returning, reservation queue and circulation queries."""
import datetime
import sqlite3

from config.settings import LOAN_PERIOD_DAYS, MAX_BORROW_LIMIT, MAX_RESERVATION_QUEUE
from services.auth_service import auth_service
from services.book_service import book_service
from services.common import BusinessError, clean, remove_from_queue
from services.user_service import user_service
from utils.database import db_manager
from utils.logger import log_error, log_operation
from utils.validators import validator

DB_ERROR_MESSAGE = "A database error occurred. Please try again."


def _today():
    return datetime.date.today()


def _parse_date(text):
    try:
        return datetime.datetime.strptime(str(text), "%Y-%m-%d").date()
    except (TypeError, ValueError):
        return _today()


def _decorate_loan(row):
    due = _parse_date(row["BorrowTime"]) + datetime.timedelta(days=LOAN_PERIOD_DAYS)
    row["DueDate"] = due.isoformat()
    row["Overdue"] = _today() > due
    return row


class BorrowService:
    def _check_ids(self, student_id, book_id):
        ok, msg = validator.validate_student_id(student_id)
        if not ok:
            return msg
        ok, msg = validator.validate_book_id(book_id)
        if not ok:
            return msg
        return None

    def _check_authentication(self, student_id):
        """The caller must be logged in; regular users may only act on their own account."""
        current = auth_service.current_user
        if current is None:
            return "You must be logged in to borrow books."
        if not current.is_administrator and current.student_id != student_id:
            return "You can only borrow books for your own account."
        return None

    def _transact(self, func):
        """Run func(tx) atomically. Returns (success, message)."""
        try:
            with db_manager.transaction() as tx:
                return True, func(tx)
        except BusinessError as exc:
            return False, str(exc)
        except sqlite3.Error as exc:
            log_error("CIRCULATION", str(exc))
            return False, DB_ERROR_MESSAGE

    def _active_loan_count(self, tx, student_id):
        return tx.one(
            "SELECT COUNT(*) AS c FROM user_book WHERE StudentId = ? AND BorrowState = 1", (student_id,)
        )["c"]

    def _fetch_book(self, tx, book_id):
        book = tx.one("SELECT * FROM book WHERE BookId = ?", (book_id,))
        if book is None:
            raise BusinessError("Book not found.")
        return book

    # ---- borrow -------------------------------------------------------------------------
    def _do_borrow(self, tx, sid, bid):
        book = self._fetch_book(tx, bid)
        if self._active_loan_count(tx, sid) >= MAX_BORROW_LIMIT:
            raise BusinessError(
                f"Borrowing limit reached: you may hold at most {MAX_BORROW_LIMIT} books. "
                "Please return a book first."
            )
        if tx.one("SELECT RecordId FROM user_book WHERE StudentId = ? AND BookId = ? AND BorrowState = 1",
                  (sid, bid)):
            raise BusinessError("You have already borrowed this book.")
        if book["NumCanBorrow"] <= 0 or book["NumStorage"] <= 0:
            raise BusinessError("Insufficient stock: no copies are available right now. "
                                "You can reserve this book instead.")
        own = tx.one("SELECT RecordId FROM user_book WHERE StudentId = ? AND BookId = ? "
                     "AND BorrowState = 0 AND BookingState > 0", (sid, bid))
        if own:
            remove_from_queue(tx, own["RecordId"], bid)
        today = _today()
        due = today + datetime.timedelta(days=LOAN_PERIOD_DAYS)
        tx.update(
            "INSERT INTO user_book (StudentId, BookId, BorrowTime, ReturnTime, BorrowState, BookingState) "
            "VALUES (?, ?, ?, NULL, 1, 0)",
            (sid, bid, today.isoformat()),
        )
        changed = tx.update(
            "UPDATE book SET NumStorage = NumStorage - 1, NumCanBorrow = NumCanBorrow - 1, "
            "UpdateTime = CURRENT_TIMESTAMP WHERE BookId = ? AND NumStorage > 0 AND NumCanBorrow > 0",
            (bid,),
        )
        if changed != 1:
            raise BusinessError("Insufficient stock: no copies are available right now.")
        return (f"Borrow successful: '{book['BookName']}' ({bid}). Borrowed on {today.isoformat()}, "
                f"due on {due.isoformat()}.")

    def borrow_book(self, student_id, book_id):
        sid = clean(student_id)
        bid = clean(book_id)
        error = self._check_ids(sid, bid)
        if error:
            return False, error
        error = self._check_authentication(sid)
        if error:
            return False, error
        if user_service.get_user_by_id(sid) is None:
            return False, "User not found."
        ok, result = self._transact(lambda tx: self._do_borrow(tx, sid, bid))
        if ok:
            log_operation("BORROW", sid, f"book={bid}")
        return ok, result

    # ---- return -------------------------------------------------------------------------
    def _do_return(self, tx, sid, bid):
        loan = tx.one(
            "SELECT RecordId, BorrowTime FROM user_book WHERE StudentId = ? AND BookId = ? AND BorrowState = 1 "
            "ORDER BY RecordId LIMIT 1",
            (sid, bid),
        )
        if loan is None:
            raise BusinessError("No active loan of this book was found for this student.")
        today = _today()
        tx.update(
            "UPDATE user_book SET BorrowState = 0, ReturnTime = ?, UpdateTime = CURRENT_TIMESTAMP "
            "WHERE RecordId = ?",
            (today.isoformat(), loan["RecordId"]),
        )
        tx.update(
            "UPDATE book SET NumStorage = NumStorage + 1, NumCanBorrow = NumCanBorrow + 1, "
            "UpdateTime = CURRENT_TIMESTAMP WHERE BookId = ?",
            (bid,),
        )
        book = tx.one("SELECT BookName FROM book WHERE BookId = ?", (bid,))
        title = book["BookName"] if book else bid
        message = f"Return successful: '{title}' ({bid}). Return date: {today.isoformat()}."
        if (today - _parse_date(loan["BorrowTime"])).days > LOAN_PERIOD_DAYS:
            message += " (Returned after the loan period.)"
        nxt = tx.one(
            "SELECT StudentId FROM user_book WHERE BookId = ? AND BorrowState = 0 AND BookingState > 0 "
            "ORDER BY BookingState, RecordId LIMIT 1",
            (bid,),
        )
        if nxt:
            message += (f" Next in the reservation queue: student {nxt['StudentId']} "
                        "has been notified that the book is available.")
            log_operation("RESERVATION_NOTIFY", nxt["StudentId"], f"book={bid}")
        return message

    def return_book(self, student_id, book_id):
        sid = clean(student_id)
        bid = clean(book_id)
        error = self._check_ids(sid, bid)
        if error:
            return False, error
        ok, result = self._transact(lambda tx: self._do_return(tx, sid, bid))
        if ok:
            log_operation("RETURN", sid, f"book={bid}")
        return ok, result

    # ---- reservation --------------------------------------------------------------------
    def _do_reserve(self, tx, sid, bid):
        book = self._fetch_book(tx, bid)
        if book["NumCanBorrow"] > 0:
            raise BusinessError("This book is currently available. Please borrow it directly.")
        if tx.one("SELECT RecordId FROM user_book WHERE StudentId = ? AND BookId = ? AND BorrowState = 1",
                  (sid, bid)):
            raise BusinessError("You currently have this book on loan.")
        existing = tx.one("SELECT BookingState FROM user_book WHERE StudentId = ? AND BookId = ? "
                          "AND BorrowState = 0 AND BookingState > 0", (sid, bid))
        if existing:
            raise BusinessError(f"You are already in the reservation queue for this book "
                                f"(queue number #{existing['BookingState']}).")
        count = tx.one("SELECT COUNT(*) AS c FROM user_book WHERE BookId = ? AND BorrowState = 0 "
                       "AND BookingState > 0", (bid,))["c"]
        if count >= MAX_RESERVATION_QUEUE:
            raise BusinessError(f"The reservation queue is full (maximum {MAX_RESERVATION_QUEUE}).")
        position = count + 1
        tx.update(
            "INSERT INTO user_book (StudentId, BookId, BorrowTime, ReturnTime, BorrowState, BookingState) "
            "VALUES (?, ?, ?, NULL, 0, ?)",
            (sid, bid, _today().isoformat(), position),
        )
        tx.update("UPDATE book SET NumBookinged = NumBookinged + 1, UpdateTime = CURRENT_TIMESTAMP "
                  "WHERE BookId = ?", (bid,))
        return (f"Reservation successful for '{book['BookName']}' ({bid}). "
                f"Your queue number is #{position}.")

    def reserve_book(self, student_id, book_id):
        sid = clean(student_id)
        bid = clean(book_id)
        error = self._check_ids(sid, bid)
        if error:
            return False, error
        if user_service.get_user_by_id(sid) is None:
            return False, "User not found."
        ok, result = self._transact(lambda tx: self._do_reserve(tx, sid, bid))
        if ok:
            log_operation("RESERVE", sid, f"book={bid}")
        return ok, result

    def _do_cancel(self, tx, sid, bid):
        rec = tx.one("SELECT RecordId FROM user_book WHERE StudentId = ? AND BookId = ? AND BorrowState = 0 "
                     "AND BookingState > 0", (sid, bid))
        if rec is None:
            raise BusinessError("You have no reservation for this book.")
        remove_from_queue(tx, rec["RecordId"], bid)
        return "Reservation cancelled. The remaining queue numbers have been updated."

    def cancel_reservation(self, student_id, book_id):
        sid = clean(student_id)
        bid = clean(book_id)
        error = self._check_ids(sid, bid)
        if error:
            return False, error
        ok, result = self._transact(lambda tx: self._do_cancel(tx, sid, bid))
        if ok:
            log_operation("RESERVE_CANCEL", sid, f"book={bid}")
        return ok, result

    # ---- queries ------------------------------------------------------------------------
    def get_user_records(self, student_id):
        """Return {'borrowed': [...], 'reservations': [...], 'history': [...]} for a student."""
        sid = clean(student_id)
        borrowed = db_manager.execute_query(
            "SELECT u.RecordId, u.BookId, b.BookName, u.BorrowTime FROM user_book u "
            "JOIN book b ON b.BookId = u.BookId "
            "WHERE u.StudentId = ? AND u.BorrowState = 1 ORDER BY u.BorrowTime, u.RecordId",
            (sid,),
        )
        for row in borrowed:
            _decorate_loan(row)
        reservations = db_manager.execute_query(
            "SELECT u.BookingState AS QueueNumber, u.BookId, b.BookName FROM user_book u "
            "JOIN book b ON b.BookId = u.BookId "
            "WHERE u.StudentId = ? AND u.BorrowState = 0 AND u.BookingState > 0 ORDER BY u.BookingState",
            (sid,),
        )
        history = db_manager.execute_query(
            "SELECT u.BookId, b.BookName, u.BorrowTime, u.ReturnTime FROM user_book u "
            "JOIN book b ON b.BookId = u.BookId "
            "WHERE u.StudentId = ? AND u.BorrowState = 0 AND u.BookingState = 0 AND u.ReturnTime IS NOT NULL "
            "ORDER BY u.ReturnTime DESC, u.RecordId DESC",
            (sid,),
        )
        return {"borrowed": borrowed, "reservations": reservations, "history": history}

    def get_active_loans(self):
        """All currently borrowed items with due date and overdue flag (admin view)."""
        rows = db_manager.execute_query(
            "SELECT u.RecordId, u.StudentId, us.Name, u.BookId, b.BookName, u.BorrowTime "
            "FROM user_book u JOIN user us ON us.StudentId = u.StudentId "
            "JOIN book b ON b.BookId = u.BookId "
            "WHERE u.BorrowState = 1 ORDER BY u.BorrowTime, u.RecordId"
        )
        return [_decorate_loan(r) for r in rows]

    def get_book_circulation(self, book_id):
        """Detailed book status: book data, current borrowers, reservation queue and total loans."""
        bid = clean(book_id)
        book = book_service.get_book_by_id(bid)
        if book is None:
            return None
        borrowers = db_manager.execute_query(
            "SELECT u.StudentId, us.Name, u.BorrowTime FROM user_book u "
            "JOIN user us ON us.StudentId = u.StudentId "
            "WHERE u.BookId = ? AND u.BorrowState = 1 ORDER BY u.BorrowTime, u.RecordId",
            (bid,),
        )
        for row in borrowers:
            _decorate_loan(row)
        reservations = db_manager.execute_query(
            "SELECT u.BookingState AS QueueNumber, u.StudentId, us.Name FROM user_book u "
            "JOIN user us ON us.StudentId = u.StudentId "
            "WHERE u.BookId = ? AND u.BorrowState = 0 AND u.BookingState > 0 ORDER BY u.BookingState",
            (bid,),
        )
        total_rows = db_manager.execute_query(
            "SELECT COUNT(*) AS c FROM user_book WHERE BookId = ? AND (BorrowState = 1 OR ReturnTime IS NOT NULL)",
            (bid,),
        )
        total = total_rows[0]["c"] if total_rows else 0
        return {"book": book, "borrowers": borrowers, "reservations": reservations, "total_loans": total}


borrow_service = BorrowService()
