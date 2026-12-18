"""Circulation service: borrowing, returning, reserving and reservation queues."""
import datetime

from config.settings import BORROW_LIMIT, LOAN_DAYS
from models.circulation import Circulation
from services.auth_service import current_actor
from utils.database import DatabaseError, db_manager
from utils.logger import log_operation
from utils.validators import validator

CIRCULATION_SELECT = (
    "SELECT ur.RecordId AS RecordId, ur.StudentId AS StudentId, ur.BookId AS BookId, "
    "ur.BorrowTime AS BorrowTime, ur.ReturnTime AS ReturnTime, ur.BorrowState AS BorrowState, "
    "ur.BookingState AS BookingState, ur.CreateTime AS CreateTime, ur.UpdateTime AS UpdateTime, "
    "b.BookName AS BookName FROM user_book ur LEFT JOIN book b ON b.BookId = ur.BookId"
)


def fetch_circulations(where_clause, params=()):
    """Run a circulation query; where_clause must use the 'ur' alias and include any ORDER BY."""
    rows = db_manager.execute_query(f"{CIRCULATION_SELECT} WHERE {where_clause}", params)
    return [Circulation.from_row(row) for row in rows]


def _today():
    return datetime.date.today()


class BorrowService:
    @staticmethod
    def _validate_ids(student_id, book_id):
        ok, error = validator.validate_student_id(student_id)
        if not ok:
            return False, error
        ok, error = validator.validate_book_id(book_id)
        if not ok:
            return False, error
        return True, ""

    def borrow_book(self, student_id, book_id):
        """Borrow a book; stock (NumStorage) and available copies (NumCanBorrow) drop by 1."""
        ok, error = self._validate_ids(student_id, book_id)
        if not ok:
            return False, error
        sid = str(student_id).strip()
        bid = str(book_id).strip()
        today = _today()
        try:
            with db_manager.transaction() as conn:
                if conn.execute("SELECT 1 FROM user WHERE StudentId = ?", (sid,)).fetchone() is None:
                    return False, "Student ID not found."
                book = conn.execute(
                    "SELECT BookName, NumStorage, NumCanBorrow, NumBookinged FROM book WHERE BookId = ?",
                    (bid,)).fetchone()
                if book is None:
                    return False, f"Book ID '{bid}' does not exist."
                book_name = book["BookName"]
                available = book["NumCanBorrow"]
                same_book = conn.execute(
                    "SELECT COUNT(*) AS cnt FROM user_book WHERE StudentId = ? AND BookId = ? "
                    "AND BorrowState = 1", (sid, bid)).fetchone()["cnt"]
                if same_book:
                    return False, "You have already borrowed this book and have not returned it yet."
                borrowed = conn.execute(
                    "SELECT COUNT(*) AS cnt FROM user_book WHERE StudentId = ? AND BorrowState = 1",
                    (sid,)).fetchone()["cnt"]
                if borrowed >= BORROW_LIMIT:
                    return False, (f"Borrowing limit reached: you already hold {borrowed} book(s) "
                                   f"(limit {BORROW_LIMIT}). Return a book first.")
                reservation = conn.execute(
                    "SELECT RecordId, BookingState FROM user_book WHERE StudentId = ? AND BookId = ? "
                    "AND BorrowState = 0 AND BookingState > 0", (sid, bid)).fetchone()
                if reservation is None:
                    if available <= book["NumBookinged"]:
                        if available <= 0:
                            return False, (f"Insufficient stock: no copies of '{book_name}' are available. "
                                           "Use the reservation function to join the queue.")
                        return False, (f"All available copies of '{book_name}' are reserved for students "
                                       "in the queue. Please reserve the book instead.")
                    conn.execute(
                        "INSERT INTO user_book (StudentId, BookId, BorrowTime, BorrowState, BookingState) "
                        "VALUES (?, ?, ?, 1, 0)", (sid, bid, today.isoformat()))
                else:
                    position = reservation["BookingState"]
                    if position > available:
                        return False, (f"You are number {position} in the reservation queue and no copy "
                                       "is available for you yet.")
                    conn.execute(
                        "UPDATE user_book SET BorrowState = 1, BookingState = 0, BorrowTime = ?, "
                        "UpdateTime = CURRENT_TIMESTAMP WHERE RecordId = ?",
                        (today.isoformat(), reservation["RecordId"]))
                    conn.execute(
                        "UPDATE user_book SET BookingState = BookingState - 1, "
                        "UpdateTime = CURRENT_TIMESTAMP WHERE BookId = ? AND BorrowState = 0 "
                        "AND BookingState > ?", (bid, position))
                    conn.execute(
                        "UPDATE book SET NumBookinged = NumBookinged - 1 WHERE BookId = ?", (bid,))
                conn.execute(
                    "UPDATE book SET NumStorage = NumStorage - 1, NumCanBorrow = NumCanBorrow - 1, "
                    "UpdateTime = CURRENT_TIMESTAMP WHERE BookId = ?", (bid,))
                remaining = available - 1
        except DatabaseError as exc:
            return False, str(exc)
        due = today + datetime.timedelta(days=LOAN_DAYS)
        log_operation("BORROW", current_actor(), f"student={sid} book={bid}")
        return True, (f"Borrowing successful! '{book_name}' (ID: {bid}) borrowed on {today.isoformat()}. "
                      f"Due date: {due.isoformat()} ({LOAN_DAYS} days). "
                      f"Remaining available copies: {remaining}.")

    def return_book(self, student_id, book_id):
        """Return a borrowed book; stock and available copies rise by 1 and the queue is notified."""
        ok, error = self._validate_ids(student_id, book_id)
        if not ok:
            return False, error
        sid = str(student_id).strip()
        bid = str(book_id).strip()
        today = _today()
        try:
            with db_manager.transaction() as conn:
                record = conn.execute(
                    "SELECT RecordId, BorrowTime FROM user_book WHERE StudentId = ? AND BookId = ? "
                    "AND BorrowState = 1 ORDER BY BorrowTime, RecordId LIMIT 1", (sid, bid)).fetchone()
                if record is None:
                    return False, "No active loan of this book was found for this student ID."
                conn.execute(
                    "UPDATE user_book SET BorrowState = 0, ReturnTime = ?, "
                    "UpdateTime = CURRENT_TIMESTAMP WHERE RecordId = ?",
                    (today.isoformat(), record["RecordId"]))
                conn.execute(
                    "UPDATE book SET NumStorage = NumStorage + 1, NumCanBorrow = NumCanBorrow + 1, "
                    "UpdateTime = CURRENT_TIMESTAMP WHERE BookId = ?", (bid,))
                book = conn.execute("SELECT BookName FROM book WHERE BookId = ?", (bid,)).fetchone()
                next_reader = conn.execute(
                    "SELECT StudentId, BookingState FROM user_book WHERE BookId = ? AND BorrowState = 0 "
                    "AND BookingState > 0 ORDER BY BookingState LIMIT 1", (bid,)).fetchone()
                borrow_date_text = record["BorrowTime"]
        except DatabaseError as exc:
            return False, str(exc)
        message = f"Return successful! '{book['BookName']}' (ID: {bid}) returned on {today.isoformat()}."
        try:
            days_out = (today - datetime.date.fromisoformat(str(borrow_date_text)[:10])).days
            if days_out > LOAN_DAYS:
                message += f" Note: returned {days_out - LOAN_DAYS} day(s) after the due date."
        except ValueError:
            pass
        if next_reader is not None:
            message += (f" Reservation queue: student {next_reader['StudentId']} (queue #"
                        f"{next_reader['BookingState']}) has been notified that a copy is available.")
            log_operation("RESERVATION_NOTIFY", current_actor(),
                          f"book={bid} next={next_reader['StudentId']}")
        log_operation("RETURN", current_actor(), f"student={sid} book={bid}")
        return True, message

    def reserve_book(self, student_id, book_id):
        """Join the reservation queue for a book with no free copies. Returns (success, message)."""
        ok, error = self._validate_ids(student_id, book_id)
        if not ok:
            return False, error
        sid = str(student_id).strip()
        bid = str(book_id).strip()
        today = _today()
        try:
            with db_manager.transaction() as conn:
                if conn.execute("SELECT 1 FROM user WHERE StudentId = ?", (sid,)).fetchone() is None:
                    return False, "Student ID not found."
                book = conn.execute(
                    "SELECT BookName, NumStorage, NumCanBorrow, NumBookinged FROM book WHERE BookId = ?",
                    (bid,)).fetchone()
                if book is None:
                    return False, f"Book ID '{bid}' does not exist."
                book_name = book["BookName"]
                existing = conn.execute(
                    "SELECT COUNT(*) AS cnt FROM user_book WHERE StudentId = ? AND BookId = ? "
                    "AND (BorrowState = 1 OR BookingState > 0)", (sid, bid)).fetchone()["cnt"]
                if existing:
                    return False, "You already have an active loan or reservation for this book."
                if book["NumCanBorrow"] > book["NumBookinged"]:
                    return False, (f"'{book_name}' has copies available now. Please borrow it directly "
                                   "instead of reserving it.")
                on_loan = conn.execute(
                    "SELECT COUNT(*) AS cnt FROM user_book WHERE BookId = ? AND BorrowState = 1",
                    (bid,)).fetchone()["cnt"]
                total_copies = book["NumStorage"] + on_loan
                if book["NumBookinged"] >= total_copies:
                    return False, f"The reservation queue for '{book_name}' is full."
                position = book["NumBookinged"] + 1
                conn.execute(
                    "INSERT INTO user_book (StudentId, BookId, BorrowTime, BorrowState, BookingState) "
                    "VALUES (?, ?, ?, 0, ?)", (sid, bid, today.isoformat(), position))
                conn.execute(
                    "UPDATE book SET NumBookinged = NumBookinged + 1, UpdateTime = CURRENT_TIMESTAMP "
                    "WHERE BookId = ?", (bid,))
        except DatabaseError as exc:
            return False, str(exc)
        log_operation("RESERVE", current_actor(), f"student={sid} book={bid} queue={position}")
        return True, (f"Reservation successful! Your queue number for '{book_name}' (ID: {bid}) "
                      f"is {position}.")

    def cancel_reservation(self, student_id, book_id):
        """Cancel the caller's reservation and move later queue entries forward."""
        ok, error = self._validate_ids(student_id, book_id)
        if not ok:
            return False, error
        sid = str(student_id).strip()
        bid = str(book_id).strip()
        try:
            with db_manager.transaction() as conn:
                record = conn.execute(
                    "SELECT RecordId, BookingState FROM user_book WHERE StudentId = ? AND BookId = ? "
                    "AND BorrowState = 0 AND BookingState > 0", (sid, bid)).fetchone()
                if record is None:
                    return False, "You have no reservation for this book."
                position = record["BookingState"]
                conn.execute("DELETE FROM user_book WHERE RecordId = ?", (record["RecordId"],))
                conn.execute(
                    "UPDATE user_book SET BookingState = BookingState - 1, UpdateTime = CURRENT_TIMESTAMP "
                    "WHERE BookId = ? AND BorrowState = 0 AND BookingState > ?", (bid, position))
                conn.execute(
                    "UPDATE book SET NumBookinged = NumBookinged - 1, UpdateTime = CURRENT_TIMESTAMP "
                    "WHERE BookId = ?", (bid,))
        except DatabaseError as exc:
            return False, str(exc)
        log_operation("CANCEL_RESERVATION", current_actor(), f"student={sid} book={bid}")
        return True, f"Reservation for book ID '{bid}' (queue #{position}) has been cancelled."

    def get_active_loans(self, student_id):
        sid = str(student_id or "").strip()
        return fetch_circulations(
            "ur.StudentId = ? AND ur.BorrowState = 1 ORDER BY ur.BorrowTime, ur.RecordId", (sid,))

    def get_all_active_loans(self):
        return fetch_circulations("ur.BorrowState = 1 ORDER BY ur.BorrowTime, ur.RecordId")

    def get_overdue_loans(self):
        return [record for record in self.get_all_active_loans() if record.is_overdue]

    def get_reservation_queue(self, book_id):
        bid = str(book_id or "").strip()
        return fetch_circulations(
            "ur.BookId = ? AND ur.BorrowState = 0 AND ur.BookingState > 0 ORDER BY ur.BookingState",
            (bid,))


borrow_service = BorrowService()
