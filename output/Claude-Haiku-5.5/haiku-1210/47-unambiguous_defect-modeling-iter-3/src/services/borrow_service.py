"""Circulation operations: borrow, return, reserve, cancel reservation and queries."""
import sqlite3
from datetime import date, timedelta

from config.settings import BORROW_LIMIT_ADMIN, BORROW_LIMIT_USER, LOAN_PERIOD_DAYS
from models.entities import CirculationRecord
from services.auth_service import auth_service
from utils.database import db_manager
from utils.logger import log_error, log_operation, log_system_event
from utils.validators import validator

DB_ERROR = "Database error: the operation was rolled back. Please try again."

_RECORD_SELECT = ("SELECT u.StudentId, u.BookId, u.BorrowTime, u.ReturnTime, u.BorrowState, "
                  "u.BookingState, u.CreateTime, u.UpdateTime, b.BookName "
                  "FROM user_book u JOIN book b ON b.BookId = u.BookId ")


class BorrowService:
    @staticmethod
    def _clean(value) -> str:
        return "" if value is None else str(value).strip()

    @staticmethod
    def _today() -> str:
        return date.today().isoformat()

    @staticmethod
    def _identity_check(student_id):
        current = auth_service.current_user
        if current is None or current.is_administrator or current.student_id == student_id:
            return True, ""
        return False, "Identity check failed: you can only manage your own circulation records."

    def _validate(self, student_id, book_id):
        ok, error = validator.validate_student_id(student_id)
        if not ok:
            return False, error
        ok, error = validator.validate_book_id(book_id)
        if not ok:
            return False, error
        return self._identity_check(student_id)

    # ----- borrowing ---------------------------------------------------------
    def borrow_book(self, student_id, book_id):
        sid = self._clean(student_id)
        bid = self._clean(book_id)
        ok, error = self._validate(sid, bid)
        if not ok:
            return False, error
        try:
            with db_manager.transaction() as conn:
                user = db_manager.fetch_one(conn, "SELECT StudentId, IsAdmin FROM user WHERE StudentId = ?",
                                            (sid,))
                if user is None:
                    return False, "Identity check failed: this student ID is not registered."
                book = db_manager.fetch_one(conn, "SELECT * FROM book WHERE BookId = ?", (bid,))
                if book is None:
                    return False, f"Book {bid} does not exist."
                title = book["BookName"]
                rec = db_manager.fetch_one(conn, "SELECT * FROM user_book WHERE StudentId = ? AND BookId = ?",
                                           (sid, bid))
                if rec is not None and int(rec["BorrowState"] or 0) == 1:
                    return False, f"Duplicate borrow: '{title}' is already on loan to you."
                active = db_manager.fetch_one(
                    conn, "SELECT COUNT(*) AS c FROM user_book WHERE StudentId = ? AND BorrowState = 1",
                    (sid,))
                active_count = int(active["c"]) if active else 0
                limit = BORROW_LIMIT_ADMIN if int(user["IsAdmin"] or 0) == 1 else BORROW_LIMIT_USER
                if active_count >= limit:
                    return False, (f"Borrowing limit reached: {active_count}/{limit} books on loan. "
                                   "Return a book before borrowing another.")
                queue_pos = int(rec["BookingState"] or 0) if rec is not None else 0
                available = int(book["NumCanBorrow"] or 0)
                if queue_pos > 0:
                    if available < queue_pos:
                        return False, (f"Not available yet: you are number {queue_pos} in the reservation "
                                       f"queue and {available} copy(ies) are available.")
                    db_manager.run(conn, "UPDATE user_book SET BookingState = 0, "
                                         "UpdateTime = CURRENT_TIMESTAMP WHERE StudentId = ? AND BookId = ?",
                                   (sid, bid))
                    db_manager.run(conn, "UPDATE user_book SET BookingState = BookingState - 1 "
                                         "WHERE BookId = ? AND BookingState > ?", (bid, queue_pos))
                    db_manager.run(conn, "UPDATE book SET NumBookinged = MAX(NumBookinged - 1, 0) "
                                         "WHERE BookId = ?", (bid,))
                else:
                    if available <= 0:
                        return False, (f"Insufficient stock: '{title}' has no available copies. "
                                       "You can reserve it instead.")
                    if available - int(book["NumBookinged"] or 0) <= 0:
                        return False, ("Insufficient stock: the remaining copies are reserved for queued "
                                       "users. You can join the reservation queue.")
                db_manager.run(conn, "UPDATE book SET NumCanBorrow = NumCanBorrow - 1, "
                                     "UpdateTime = CURRENT_TIMESTAMP WHERE BookId = ?", (bid,))
                today = self._today()
                if rec is None:
                    db_manager.run(conn, "INSERT INTO user_book (StudentId, BookId, BorrowTime, ReturnTime, "
                                         "BorrowState, BookingState) VALUES (?, ?, ?, NULL, 1, 0)",
                                   (sid, bid, today))
                else:
                    db_manager.run(conn, "UPDATE user_book SET BorrowTime = ?, ReturnTime = NULL, "
                                         "BorrowState = 1, BookingState = 0, "
                                         "UpdateTime = CURRENT_TIMESTAMP WHERE StudentId = ? AND BookId = ?",
                                   (today, sid, bid))
                remaining = available - 1
        except sqlite3.Error as exc:
            log_error("borrow book", f"{sid}/{bid}: {exc}")
            return False, DB_ERROR
        due = date.today() + timedelta(days=LOAN_PERIOD_DAYS)
        log_operation("borrow", sid, f"book_id={bid}")
        return True, (f"Borrow successful: '{title}' (ID {bid}) borrowed on {today}, due {due.isoformat()}. "
                      f"Available copies now: {remaining}.")

    # ----- returning ---------------------------------------------------------
    def return_book(self, student_id, book_id):
        sid = self._clean(student_id)
        bid = self._clean(book_id)
        ok, error = self._validate(sid, bid)
        if not ok:
            return False, error
        try:
            with db_manager.transaction() as conn:
                rec = db_manager.fetch_one(conn, "SELECT * FROM user_book WHERE StudentId = ? AND BookId = ?",
                                           (sid, bid))
                if rec is None or int(rec["BorrowState"] or 0) != 1:
                    return False, "No active loan found for this student ID and book ID."
                book = db_manager.fetch_one(conn, "SELECT * FROM book WHERE BookId = ?", (bid,))
                if book is None:
                    return False, "Book record not found."
                today = self._today()
                db_manager.run(conn, "UPDATE user_book SET BorrowState = 0, ReturnTime = ?, "
                                     "UpdateTime = CURRENT_TIMESTAMP WHERE StudentId = ? AND BookId = ?",
                               (today, sid, bid))
                new_available = min(int(book["NumCanBorrow"] or 0) + 1, int(book["NumStorage"] or 0))
                db_manager.run(conn, "UPDATE book SET NumCanBorrow = ?, UpdateTime = CURRENT_TIMESTAMP "
                                     "WHERE BookId = ?", (new_available, bid))
                next_user = db_manager.fetch_one(
                    conn, "SELECT StudentId FROM user_book WHERE BookId = ? AND BookingState > 0 "
                          "ORDER BY BookingState LIMIT 1", (bid,))
        except sqlite3.Error as exc:
            log_error("return book", f"{sid}/{bid}: {exc}")
            return False, DB_ERROR
        message = (f"Return successful: '{book['BookName']}' returned on {today}. "
                   f"Available copies now: {new_available}.")
        if next_user is not None:
            message += (f" Reservation notice: student {next_user['StudentId']} is first in the queue "
                        "and may now borrow this book.")
            log_system_event("reservation ready", f"book={bid} student={next_user['StudentId']}")
        log_operation("return", sid, f"book_id={bid}")
        return True, message

    # ----- reservations ------------------------------------------------------
    def reserve_book(self, student_id, book_id):
        sid = self._clean(student_id)
        bid = self._clean(book_id)
        ok, error = self._validate(sid, bid)
        if not ok:
            return False, error
        try:
            with db_manager.transaction() as conn:
                user = db_manager.fetch_one(conn, "SELECT StudentId FROM user WHERE StudentId = ?", (sid,))
                if user is None:
                    return False, "Identity check failed: this student ID is not registered."
                book = db_manager.fetch_one(conn, "SELECT * FROM book WHERE BookId = ?", (bid,))
                if book is None:
                    return False, f"Book {bid} does not exist."
                title = book["BookName"]
                rec = db_manager.fetch_one(conn, "SELECT * FROM user_book WHERE StudentId = ? AND BookId = ?",
                                           (sid, bid))
                if rec is not None and int(rec["BorrowState"] or 0) == 1:
                    return False, "You already have this book on loan."
                if rec is not None and int(rec["BookingState"] or 0) > 0:
                    return False, (f"You are already in the reservation queue for this book "
                                   f"(position {int(rec['BookingState'])}).")
                total = int(book["NumStorage"] or 0)
                available = int(book["NumCanBorrow"] or 0)
                queued = int(book["NumBookinged"] or 0)
                if total == 0:
                    return False, f"'{title}' has no copies in the library and cannot be reserved."
                if available - queued > 0:
                    return False, (f"'{title}' has {available - queued} available copy(ies). "
                                   "Borrow it instead of reserving.")
                if queued >= total:
                    return False, f"The reservation queue is full ({queued}/{total})."
                position = queued + 1
                db_manager.run(conn, "UPDATE book SET NumBookinged = NumBookinged + 1, "
                                     "UpdateTime = CURRENT_TIMESTAMP WHERE BookId = ?", (bid,))
                if rec is None:
                    db_manager.run(conn, "INSERT INTO user_book (StudentId, BookId, BorrowTime, ReturnTime, "
                                         "BorrowState, BookingState) VALUES (?, ?, ?, NULL, 0, ?)",
                                   (sid, bid, self._today(), position))
                else:
                    db_manager.run(conn, "UPDATE user_book SET BookingState = ?, "
                                         "UpdateTime = CURRENT_TIMESTAMP WHERE StudentId = ? AND BookId = ?",
                                   (position, sid, bid))
        except sqlite3.Error as exc:
            log_error("reserve book", f"{sid}/{bid}: {exc}")
            return False, DB_ERROR
        log_operation("reserve", sid, f"book_id={bid} queue={position}")
        return True, f"Reservation successful for '{title}'. Your queue number is {position}."

    def cancel_reservation(self, student_id, book_id):
        sid = self._clean(student_id)
        bid = self._clean(book_id)
        ok, error = self._validate(sid, bid)
        if not ok:
            return False, error
        try:
            with db_manager.transaction() as conn:
                rec = db_manager.fetch_one(conn, "SELECT * FROM user_book WHERE StudentId = ? AND BookId = ?",
                                           (sid, bid))
                if rec is None or int(rec["BookingState"] or 0) == 0:
                    return False, "You have no reservation for this book."
                position = int(rec["BookingState"])
                if rec["ReturnTime"] is None and int(rec["BorrowState"] or 0) == 0:
                    db_manager.run(conn, "DELETE FROM user_book WHERE StudentId = ? AND BookId = ?",
                                   (sid, bid))
                else:
                    db_manager.run(conn, "UPDATE user_book SET BookingState = 0, "
                                         "UpdateTime = CURRENT_TIMESTAMP WHERE StudentId = ? AND BookId = ?",
                                   (sid, bid))
                db_manager.run(conn, "UPDATE user_book SET BookingState = BookingState - 1 "
                                     "WHERE BookId = ? AND BookingState > ?", (bid, position))
                db_manager.run(conn, "UPDATE book SET NumBookinged = MAX(NumBookinged - 1, 0) "
                                     "WHERE BookId = ?", (bid,))
        except sqlite3.Error as exc:
            log_error("cancel reservation", f"{sid}/{bid}: {exc}")
            return False, DB_ERROR
        log_operation("cancel reservation", sid, f"book_id={bid}")
        return True, f"Reservation for book {bid} has been cancelled."

    # ----- queries -----------------------------------------------------------
    @staticmethod
    def _query(where, params=(), order="u.BorrowTime"):
        rows = db_manager.execute_query(_RECORD_SELECT + f"WHERE {where} ORDER BY {order}", params)
        return [CirculationRecord.from_row(row) for row in rows]

    def get_user_loans(self, student_id):
        return self._query("u.StudentId = ? AND u.BorrowState = 1", (self._clean(student_id),))

    def get_user_reservations(self, student_id):
        return self._query("u.StudentId = ? AND u.BookingState > 0", (self._clean(student_id),),
                           "u.BookingState")

    def get_user_history(self, student_id):
        return self._query("u.StudentId = ? AND u.BorrowState = 0 AND u.BookingState = 0 "
                           "AND u.ReturnTime IS NOT NULL", (self._clean(student_id),),
                           "u.ReturnTime DESC")

    def list_active_loans(self):
        return self._query("u.BorrowState = 1")

    def list_reservations(self):
        return self._query("u.BookingState > 0", (), "u.BookId, u.BookingState")

    def get_book_circulation(self, book_id):
        return self._query("u.BookId = ? AND (u.BorrowState = 1 OR u.BookingState > 0 "
                           "OR u.ReturnTime IS NOT NULL)", (self._clean(book_id),),
                           "u.BorrowTime DESC")


borrow_service = BorrowService()
