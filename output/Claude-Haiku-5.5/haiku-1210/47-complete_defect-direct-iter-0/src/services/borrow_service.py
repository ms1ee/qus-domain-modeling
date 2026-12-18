"""Circulation logic: borrowing, returning, reservation queues and loan history."""
from datetime import date, timedelta

from config import settings
from models.entities import LOAN_SELECT_SQL, LoanRecord, parse_date
from services.reservation_queue import drop_reservation, next_queue_position
from utils.database import BusinessError, DatabaseError, db_manager
from utils.logger import log_operation, log_system_event


def _clean_id(value):
    return (value or "").strip()


class BorrowService:
    def __init__(self):
        self.db = db_manager

    @staticmethod
    def _active_loan_count(tx, student_id):
        return int(tx.query(
            "SELECT COUNT(*) AS c FROM user_book WHERE StudentId = ? AND BorrowState = 1",
            (student_id,))[0]["c"])

    # ----- borrow ----------------------------------------------------------
    def borrow_book(self, student_id, book_id):
        sid = _clean_id(student_id)
        bid = _clean_id(book_id)
        if not sid or not bid:
            return False, "Student ID and Book ID are required."
        try:
            with self.db.transaction() as tx:
                if not tx.query("SELECT StudentId FROM user WHERE StudentId = ?", (sid,)):
                    raise BusinessError("User not found.")
                rows = tx.query("SELECT * FROM book WHERE BookId = ?", (bid,))
                if not rows:
                    raise BusinessError("Book not found.")
                book = rows[0]
                if tx.query("SELECT RecordId FROM user_book WHERE StudentId = ? AND BookId = ? AND BorrowState = 1",
                            (sid, bid)):
                    raise BusinessError("You have already borrowed this book. Return it before borrowing again.")
                loans = self._active_loan_count(tx, sid)
                if loans >= settings.MAX_BORROW_LIMIT:
                    raise BusinessError(
                        f"Borrowing limit reached: you may hold at most {settings.MAX_BORROW_LIMIT} books at a time.")
                queue = tx.query(
                    "SELECT RecordId, StudentId, BookingState FROM user_book "
                    "WHERE BookId = ? AND BorrowState = 0 AND BookingState > 0 ORDER BY BookingState, RecordId",
                    (bid,))
                own = next((q for q in queue if q["StudentId"] == sid), None)
                if int(book["NumStorage"]) <= 0:
                    raise BusinessError(
                        f"Insufficient stock: '{book['BookName']}' is out of stock. "
                        "Use the reserve function to join the waiting queue.")
                if queue and queue[0]["StudentId"] != sid:
                    raise BusinessError(
                        "Available copies are reserved for users ahead of you in the queue. "
                        "Reserve this book to join the queue.")
                today = date.today().isoformat()
                if own is not None:
                    tx.update(
                        "UPDATE user_book SET BorrowState = 1, BookingState = 0, BorrowTime = ?, "
                        "ReturnTime = NULL, UpdateTime = CURRENT_TIMESTAMP WHERE RecordId = ?",
                        (today, own["RecordId"]))
                    tx.update(
                        "UPDATE user_book SET BookingState = BookingState - 1, UpdateTime = CURRENT_TIMESTAMP "
                        "WHERE BookId = ? AND BorrowState = 0 AND BookingState > ?",
                        (bid, own["BookingState"]))
                    tx.update(
                        "UPDATE book SET NumBookinged = CASE WHEN NumBookinged > 0 THEN NumBookinged - 1 ELSE 0 END "
                        "WHERE BookId = ?", (bid,))
                else:
                    tx.update(
                        "INSERT INTO user_book (StudentId, BookId, BorrowTime, ReturnTime, BorrowState, BookingState) "
                        "VALUES (?, ?, ?, NULL, 1, 0)", (sid, bid, today))
                changed = tx.update(
                    "UPDATE book SET NumStorage = NumStorage - 1, "
                    "NumCanBorrow = CASE WHEN NumCanBorrow > 0 THEN NumCanBorrow - 1 ELSE 0 END, "
                    "UpdateTime = CURRENT_TIMESTAMP WHERE BookId = ? AND NumStorage > 0",
                    (bid,))
                if changed == 0:
                    raise BusinessError("Insufficient stock. The last copy was just taken by another reader.")
                title = book["BookName"]
        except (BusinessError, DatabaseError) as exc:
            return False, str(exc)
        due = date.today() + timedelta(days=settings.LOAN_PERIOD_DAYS)
        log_operation("BORROW", sid, f"book={bid}; due={due.isoformat()}")
        remaining = settings.MAX_BORROW_LIMIT - loans - 1
        return True, (f"Borrowing successful! '{title}' (ID: {bid}) is borrowed. "
                      f"Due date: {due.isoformat()}. You can borrow {remaining} more book(s).")

    # ----- return ----------------------------------------------------------
    def return_book(self, student_id, book_id):
        sid = _clean_id(student_id)
        bid = _clean_id(book_id)
        if not sid or not bid:
            return False, "Student ID and Book ID are required."
        try:
            with self.db.transaction() as tx:
                loans = tx.query(
                    LOAN_SELECT_SQL + " WHERE ub.StudentId = ? AND ub.BookId = ? AND ub.BorrowState = 1 "
                    "ORDER BY ub.RecordId LIMIT 1",
                    (sid, bid))
                if not loans:
                    raise BusinessError("No active loan found for this student and book.")
                loan = loans[0]
                today = date.today()
                tx.update(
                    "UPDATE user_book SET BorrowState = 0, ReturnTime = ?, UpdateTime = CURRENT_TIMESTAMP "
                    "WHERE RecordId = ?",
                    (today.isoformat(), loan["RecordId"]))
                tx.update(
                    "UPDATE book SET NumStorage = NumStorage + 1, NumCanBorrow = NumCanBorrow + 1, "
                    "UpdateTime = CURRENT_TIMESTAMP WHERE BookId = ?",
                    (bid,))
                queue = tx.query(
                    "SELECT StudentId FROM user_book WHERE BookId = ? AND BorrowState = 0 AND BookingState > 0 "
                    "ORDER BY BookingState, RecordId LIMIT 1",
                    (bid,))
                next_student = queue[0]["StudentId"] if queue else None
                title = loan["BookName"] or bid
                borrowed_on = parse_date(loan["BorrowTime"])
        except (BusinessError, DatabaseError) as exc:
            return False, str(exc)
        message = f"Return successful! '{title}' (ID: {bid}) has been returned."
        if borrowed_on and (today - borrowed_on).days > settings.LOAN_PERIOD_DAYS:
            message += f" Note: it was returned after the {settings.LOAN_PERIOD_DAYS}-day loan period."
        if next_student:
            message += f" Reservation notice: student {next_student} is first in the queue for this book."
            log_system_event("RESERVATION_NOTICE", f"book={bid}; next_student={next_student}")
        log_operation("RETURN", sid, f"book={bid}")
        return True, message

    # ----- reservations ----------------------------------------------------
    def reserve_book(self, student_id, book_id):
        sid = _clean_id(student_id)
        bid = _clean_id(book_id)
        if not sid or not bid:
            return False, "Student ID and Book ID are required."
        try:
            with self.db.transaction() as tx:
                if not tx.query("SELECT StudentId FROM user WHERE StudentId = ?", (sid,)):
                    raise BusinessError("User not found.")
                rows = tx.query("SELECT * FROM book WHERE BookId = ?", (bid,))
                if not rows:
                    raise BusinessError("Book not found.")
                book = rows[0]
                if int(book["NumStorage"]) > 0:
                    raise BusinessError("This book is currently in stock. Borrow it directly instead of reserving.")
                existing = tx.query(
                    "SELECT BookingState FROM user_book WHERE StudentId = ? AND BookId = ? "
                    "AND BorrowState = 0 AND BookingState > 0",
                    (sid, bid))
                if existing:
                    raise BusinessError(
                        f"You are already in the queue for this book (queue number {existing[0]['BookingState']}).")
                copies_out = int(tx.query(
                    "SELECT COUNT(*) AS c FROM user_book WHERE BookId = ? AND BorrowState = 1", (bid,))[0]["c"])
                if int(book["NumBookinged"]) >= copies_out:
                    raise BusinessError(
                        "The reservation queue is full for this book (reservations cannot exceed the copies on loan).")
                position = next_queue_position(tx, bid)
                tx.update(
                    "INSERT INTO user_book (StudentId, BookId, BorrowTime, ReturnTime, BorrowState, BookingState) "
                    "VALUES (?, ?, ?, NULL, 0, ?)",
                    (sid, bid, date.today().isoformat(), position))
                tx.update(
                    "UPDATE book SET NumBookinged = NumBookinged + 1, UpdateTime = CURRENT_TIMESTAMP WHERE BookId = ?",
                    (bid,))
                title = book["BookName"]
        except (BusinessError, DatabaseError) as exc:
            return False, str(exc)
        log_operation("RESERVE", sid, f"book={bid}; queue={position}")
        return True, f"Reservation successful for '{title}'. Your queue number is {position}."

    def cancel_reservation(self, student_id, book_id):
        sid = _clean_id(student_id)
        bid = _clean_id(book_id)
        try:
            with self.db.transaction() as tx:
                rows = tx.query(
                    "SELECT RecordId, BookingState FROM user_book WHERE StudentId = ? AND BookId = ? "
                    "AND BorrowState = 0 AND BookingState > 0",
                    (sid, bid))
                if not rows:
                    raise BusinessError("You have no reservation for this book.")
                drop_reservation(tx, rows[0]["RecordId"], bid, rows[0]["BookingState"])
        except (BusinessError, DatabaseError) as exc:
            return False, str(exc)
        log_operation("RESERVE_CANCEL", sid, f"book={bid}")
        return True, "Your reservation has been cancelled and the queue was updated."

    # ----- queries ---------------------------------------------------------
    def get_user_loans(self, student_id):
        rows = self.db.execute_query(
            LOAN_SELECT_SQL + " WHERE ub.StudentId = ? AND ub.BorrowState = 1 ORDER BY ub.BorrowTime",
            (student_id,))
        return [LoanRecord.from_row(r) for r in rows]

    def count_active_loans(self, student_id):
        return int(self.db.execute_query(
            "SELECT COUNT(*) AS c FROM user_book WHERE StudentId = ? AND BorrowState = 1",
            (student_id,))[0]["c"])

    def get_user_history(self, student_id):
        """Return {'borrowed': [...], 'reserved': [...], 'returned': [...]} for a user."""
        rows = self.db.execute_query(
            LOAN_SELECT_SQL + " WHERE ub.StudentId = ? ORDER BY ub.RecordId", (student_id,))
        history = {"borrowed": [], "reserved": [], "returned": []}
        for row in rows:
            loan = LoanRecord.from_row(row)
            if loan.is_active:
                history["borrowed"].append(loan)
            elif loan.is_reservation:
                history["reserved"].append(loan)
            else:
                history["returned"].append(loan)
        return history

    def get_reservation_queue(self, book_id):
        rows = self.db.execute_query(
            LOAN_SELECT_SQL + " WHERE ub.BookId = ? AND ub.BorrowState = 0 AND ub.BookingState > 0 "
            "ORDER BY ub.BookingState",
            (book_id,))
        return [LoanRecord.from_row(r) for r in rows]

    def get_all_active_loans(self):
        rows = self.db.execute_query(
            LOAN_SELECT_SQL + " WHERE ub.BorrowState = 1 ORDER BY ub.BorrowTime, ub.RecordId")
        return [LoanRecord.from_row(r) for r in rows]

    def count_active_loans_total(self):
        return int(self.db.execute_query(
            "SELECT COUNT(*) AS c FROM user_book WHERE BorrowState = 1")[0]["c"])

    def count_reservations_total(self):
        return int(self.db.execute_query(
            "SELECT COUNT(*) AS c FROM user_book WHERE BorrowState = 0 AND BookingState > 0")[0]["c"])


borrow_service = BorrowService()
