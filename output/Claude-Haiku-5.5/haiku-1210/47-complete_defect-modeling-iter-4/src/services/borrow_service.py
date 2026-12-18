"""Circulation service: borrowing, returning and reserving books."""
import sqlite3
from datetime import date

from config import settings
from models.circulation import Circulation, due_date_for
from services.inventory import refresh_inventory, renumber_queue
from utils.database import db_manager
from utils.logger import log_error, log_operation
from utils.validators import validator

RECORD_SELECT = (
    "SELECT ub.RecordId, ub.StudentId, ub.BookId, ub.BorrowTime, ub.ReturnTime, "
    "ub.BorrowState, ub.BookingState, ub.CreateTime, ub.UpdateTime, b.BookName "
    "FROM user_book ub LEFT JOIN book b ON b.BookId = ub.BookId"
)
DB_ERROR_MESSAGE = "The operation failed due to a database error. Please try again."


def _clean(value):
    return "" if value is None else str(value).strip()


def _today():
    return date.today().isoformat()


class BorrowService:
    """Borrow, return and reservation business rules."""

    def _validate_ids(self, student_id, book_id):
        ok, err = validator.validate_student_id(student_id)
        if not ok:
            return False, err
        return validator.validate_book_id(book_id)

    def borrow_book(self, student_id, book_id):
        sid, bid = _clean(student_id), _clean(book_id)
        ok, err = self._validate_ids(sid, bid)
        if not ok:
            return False, err
        today = _today()
        try:
            with db_manager.transaction() as conn:
                if conn.execute("SELECT 1 FROM user WHERE StudentId = ?", (sid,)).fetchone() is None:
                    return False, "Student ID does not exist."
                book = conn.execute("SELECT BookName, NumStorage FROM book WHERE BookId = ?",
                                    (bid,)).fetchone()
                if book is None:
                    return False, "Book ID does not exist."
                active = conn.execute(
                    "SELECT COUNT(*) AS c FROM user_book WHERE StudentId = ? AND BorrowState = 1",
                    (sid,)).fetchone()["c"]
                if active >= settings.MAX_BORROW_LIMIT:
                    return False, (f"Borrow limit reached: at most {settings.MAX_BORROW_LIMIT} books "
                                   "can be borrowed at once. Please return a book first.")
                if conn.execute(
                        "SELECT 1 FROM user_book WHERE StudentId = ? AND BookId = ? AND BorrowState = 1",
                        (sid, bid)).fetchone():
                    return False, "You have already borrowed this book."
                if book["NumStorage"] <= 0:
                    return False, (f"Insufficient stock for '{book['BookName']}'. "
                                   "Use the reservation function to join the queue.")
                reservation = conn.execute(
                    "SELECT RecordId FROM user_book WHERE StudentId = ? AND BookId = ? AND BookingState > 0",
                    (sid, bid)).fetchone()
                if reservation is not None:
                    conn.execute(
                        "UPDATE user_book SET BorrowState = 1, BookingState = 0, BorrowTime = ?, "
                        "ReturnTime = NULL, UpdateTime = CURRENT_TIMESTAMP WHERE RecordId = ?",
                        (today, reservation["RecordId"]))
                    renumber_queue(conn, bid)
                else:
                    conn.execute(
                        "INSERT INTO user_book (StudentId, BookId, BorrowTime, BorrowState, BookingState) "
                        "VALUES (?, ?, ?, 1, 0)", (sid, bid, today))
                conn.execute("UPDATE book SET NumStorage = NumStorage - 1, "
                             "UpdateTime = CURRENT_TIMESTAMP WHERE BookId = ?", (bid,))
                refresh_inventory(bid, conn)
                book_name = book["BookName"]
        except sqlite3.Error as exc:
            log_error("borrow_book", str(exc))
            return False, DB_ERROR_MESSAGE
        log_operation("borrow_book", sid, f"book={bid}")
        return True, (f"Borrow successful: '{book_name}'. Borrow date {today}, "
                      f"due date {due_date_for(today)}.")

    def return_book(self, student_id, book_id):
        sid, bid = _clean(student_id), _clean(book_id)
        ok, err = self._validate_ids(sid, bid)
        if not ok:
            return False, err
        today = _today()
        next_sid = None
        late_days = 0
        try:
            with db_manager.transaction() as conn:
                loan = conn.execute(
                    "SELECT RecordId, BorrowTime FROM user_book "
                    "WHERE StudentId = ? AND BookId = ? AND BorrowState = 1", (sid, bid)).fetchone()
                if loan is None:
                    return False, "No active loan of this book was found for this student ID."
                borrowed_days = (date.fromisoformat(today) - date.fromisoformat(loan["BorrowTime"])).days
                if borrowed_days < 0:
                    return False, "Return time cannot be earlier than the borrow time."
                late_days = max(0, borrowed_days - settings.LOAN_PERIOD_DAYS)
                conn.execute(
                    "UPDATE user_book SET BorrowState = 0, ReturnTime = ?, "
                    "UpdateTime = CURRENT_TIMESTAMP WHERE RecordId = ?", (today, loan["RecordId"]))
                conn.execute("UPDATE book SET NumStorage = NumStorage + 1, "
                             "UpdateTime = CURRENT_TIMESTAMP WHERE BookId = ?", (bid,))
                next_row = conn.execute(
                    "SELECT StudentId FROM user_book WHERE BookId = ? AND BookingState > 0 "
                    "ORDER BY BookingState LIMIT 1", (bid,)).fetchone()
                next_sid = next_row["StudentId"] if next_row else None
                refresh_inventory(bid, conn)
        except sqlite3.Error as exc:
            log_error("return_book", str(exc))
            return False, DB_ERROR_MESSAGE
        log_operation("return_book", sid, f"book={bid} late_days={late_days}")
        message = f"Return successful. Return date {today}."
        if late_days > 0:
            message += f" The book was returned {late_days} day(s) after the due date."
        if next_sid:
            log_operation("reservation_notice", next_sid, f"book={bid} is available for pickup")
            message += (f" The next reader in the reservation queue (Student ID: {next_sid}) "
                        "has been notified that the book is available.")
        return True, message

    def reserve_book(self, student_id, book_id):
        sid, bid = _clean(student_id), _clean(book_id)
        ok, err = self._validate_ids(sid, bid)
        if not ok:
            return False, err
        today = _today()
        try:
            with db_manager.transaction() as conn:
                if conn.execute("SELECT 1 FROM user WHERE StudentId = ?", (sid,)).fetchone() is None:
                    return False, "Student ID does not exist."
                book = conn.execute("SELECT BookName, NumStorage FROM book WHERE BookId = ?",
                                    (bid,)).fetchone()
                if book is None:
                    return False, "Book ID does not exist."
                if conn.execute(
                        "SELECT 1 FROM user_book WHERE StudentId = ? AND BookId = ? AND BorrowState = 1",
                        (sid, bid)).fetchone():
                    return False, "You currently hold this book; it cannot be reserved."
                existing = conn.execute(
                    "SELECT BookingState FROM user_book WHERE StudentId = ? AND BookId = ? AND BookingState > 0",
                    (sid, bid)).fetchone()
                if existing is not None:
                    return False, (f"You are already in the reservation queue for this book "
                                   f"(queue number {existing['BookingState']}).")
                if book["NumStorage"] > 0:
                    return False, (f"'{book['BookName']}' is currently available "
                                   f"({book['NumStorage']} in stock). Please borrow it directly.")
                loans = conn.execute(
                    "SELECT COUNT(*) AS c FROM user_book WHERE BookId = ? AND BorrowState = 1",
                    (bid,)).fetchone()["c"]
                queued = conn.execute(
                    "SELECT COUNT(*) AS c FROM user_book WHERE BookId = ? AND BookingState > 0",
                    (bid,)).fetchone()["c"]
                # Reservations are capped by the number of copies in circulation (stock + on loan).
                capacity = book["NumStorage"] + loans
                if capacity == 0:
                    return False, "No copies of this book are in circulation; reservation is not possible."
                if queued >= capacity:
                    return False, "The reservation queue is full for this book."
                position = queued + 1
                conn.execute(
                    "INSERT INTO user_book (StudentId, BookId, BorrowTime, BorrowState, BookingState) "
                    "VALUES (?, ?, ?, 0, ?)", (sid, bid, today, position))
                refresh_inventory(bid, conn)
                book_name = book["BookName"]
        except sqlite3.Error as exc:
            log_error("reserve_book", str(exc))
            return False, DB_ERROR_MESSAGE
        log_operation("reserve_book", sid, f"book={bid} queue={position}")
        return True, (f"Reservation successful for '{book_name}'. "
                      f"Your queue number is {position}.")

    def get_user_records(self, student_id):
        """Return the user's borrowed items, reservations and past records as Circulation objects."""
        sid = _clean(student_id)
        result = {"borrowed": [], "reservations": [], "history": []}
        if not sid:
            return result
        rows = db_manager.execute_query(
            RECORD_SELECT + " WHERE ub.StudentId = ? ORDER BY ub.BorrowTime DESC, ub.RecordId DESC",
            (sid,))
        for row in rows:
            record = Circulation.from_row(row)
            if record.booking_state > 0:
                result["reservations"].append(record)
            elif record.borrow_state:
                result["borrowed"].append(record)
            else:
                result["history"].append(record)
        result["reservations"].sort(key=lambda r: r.booking_state)
        return result

    def get_all_active_loans(self):
        rows = db_manager.execute_query(
            RECORD_SELECT + " WHERE ub.BorrowState = 1 ORDER BY ub.BorrowTime, ub.RecordId")
        return [Circulation.from_row(row) for row in rows]


borrow_service = BorrowService()
