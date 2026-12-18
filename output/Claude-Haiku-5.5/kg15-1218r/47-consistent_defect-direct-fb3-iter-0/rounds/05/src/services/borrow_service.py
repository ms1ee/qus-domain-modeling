"""Circulation management: borrowing, returning, reservations and loan queries."""
from datetime import date, timedelta

from config.settings import (
    LOAN_PERIOD_DAYS,
    MAX_BORROW_ADMIN,
    MAX_BORROW_USER,
    MAX_COPIES_PER_USER_PER_BOOK,
)
from services.auth_service import auth_service
from services.book_service import (
    book_service,
    loaned_count,
    queued_count,
    recalculate_inventory,
    renumber_queue,
)
from utils.database import DB_UNAVAILABLE_MESSAGE, DatabaseError, db_manager
from utils.logger import log_operation, log_system_event
from utils.validators import validator

LOAN_SELECT = ("SELECT ub.RecordId, ub.StudentId, ub.BookId, b.BookName, ub.BorrowTime, "
               "ub.ReturnTime, ub.BorrowState, ub.BookingState "
               "FROM user_book ub JOIN book b ON ub.BookId = b.BookId")


def _today_text():
    return date.today().isoformat()


def _clean(value):
    return "" if value is None else str(value).strip()


def _enrich_loan(row):
    item = dict(row)
    if item.get("BorrowState") == 1 and item.get("BorrowTime"):
        try:
            borrowed = date.fromisoformat(item["BorrowTime"])
        except ValueError:
            borrowed = date.today()
        days = (date.today() - borrowed).days
        item["DaysOnLoan"] = days
        item["Status"] = "OVERDUE" if days > LOAN_PERIOD_DAYS else "On loan"
        item["DueDate"] = (borrowed + timedelta(days=LOAN_PERIOD_DAYS)).isoformat()
    return item


class BorrowService:
    """Business rules for borrowing, returning and reserving books."""

    def _query(self, sql, params=()):
        try:
            return db_manager.execute_query(sql, params)
        except DatabaseError:
            return []

    @staticmethod
    def _max_for(is_admin):
        return MAX_BORROW_ADMIN if is_admin else MAX_BORROW_USER

    def borrow_book(self, student_id, book_id):
        sid = _clean(student_id)
        bid = _clean(book_id)
        if not sid:
            return False, "Student ID cannot be empty."
        if len(sid) > 30:
            return False, "Student ID cannot exceed 30 characters."
        if not bid:
            return False, "Book ID cannot be empty."
        if len(bid) > 30:
            return False, "Book ID cannot exceed 30 characters."
        try:
            with db_manager.transaction() as conn:
                # Identity verification: the borrower must be an authenticated, registered account.
                user = conn.execute(
                    "SELECT IsAdmin FROM user WHERE StudentId = ?", (sid,)).fetchone()
                if user is None:
                    return False, (f"Authentication failed: student ID '{sid}' is not registered. "
                                   "Please log in with a registered student ID.")
                is_admin = int(user["IsAdmin"] or 0) == 1
                book = conn.execute("SELECT BookName FROM book WHERE BookId = ?", (bid,)).fetchone()
                if book is None:
                    return False, f"Book ID '{bid}' does not exist."
                title = book["BookName"]

                recalculate_inventory(conn, bid)
                stock = conn.execute(
                    "SELECT NumStorage FROM book WHERE BookId = ?", (bid,)).fetchone()
                available = stock["NumStorage"]

                # Duplicate borrowing check comes before the stock check.
                copies = conn.execute(
                    "SELECT COUNT(*) AS c FROM user_book WHERE StudentId = ? AND BookId = ? "
                    "AND BorrowState = 1", (sid, bid)).fetchone()["c"]
                if copies >= MAX_COPIES_PER_USER_PER_BOOK:
                    return False, (f"'{title}' has already been borrowed by the current user {sid} "
                                   f"(already borrowed {copies} copies; a user may borrow at most "
                                   f"{MAX_COPIES_PER_USER_PER_BOOK} copies of the same book).")

                # Inventory check.
                if available <= 0:
                    return False, (f"Insufficient stock: '{title}' is out of stock "
                                   "(insufficient stock, 0 copies available). "
                                   "You can reserve it instead.")

                total_active = conn.execute(
                    "SELECT COUNT(*) AS c FROM user_book WHERE StudentId = ? AND BorrowState = 1",
                    (sid,)).fetchone()["c"]
                limit = self._max_for(is_admin)
                if total_active >= limit:
                    return False, (f"Borrowing limit reached: {sid} already has {total_active} books "
                                   f"on loan (maximum {limit}). Return a book first.")

                today = _today_text()
                conn.execute(
                    "INSERT INTO user_book (StudentId, BookId, BorrowTime, BorrowState, BookingState) "
                    "VALUES (?, ?, ?, 1, 0)", (sid, bid, today))
                conn.execute("UPDATE book SET NumStorage = NumStorage - 1 WHERE BookId = ?", (bid,))
                recalculate_inventory(conn, bid)
                remaining = available - 1
                due = (date.today() + timedelta(days=LOAN_PERIOD_DAYS)).isoformat()
        except DatabaseError:
            return False, DB_UNAVAILABLE_MESSAGE
        log_operation("borrow", sid, f"Borrowed book {bid} ({title})")
        return True, (f"Borrow successful! '{title}' (ID: {bid}) was borrowed by {sid}. "
                      f"Borrow date: {today}, due date: {due}. Stock left: {remaining}.")

    def _notify_next(self, conn, book_id):
        """Notify the first reservation in the queue (the user is removed from the queue)."""
        head = conn.execute(
            "SELECT RecordId, StudentId FROM user_book WHERE BookId = ? AND BookingState > 0 "
            "AND BorrowState = 0 ORDER BY BookingState, RecordId LIMIT 1", (book_id,)).fetchone()
        if head is None:
            return None
        conn.execute("DELETE FROM user_book WHERE RecordId = ?", (head["RecordId"],))
        renumber_queue(conn, book_id)
        recalculate_inventory(conn, book_id)
        return head["StudentId"]

    def return_book(self, student_id, book_id):
        sid = _clean(student_id)
        bid = _clean(book_id)
        ok, message = validator.validate_student_id(sid)
        if not ok:
            return False, message
        ok, message = validator.validate_book_id(bid)
        if not ok:
            return False, message
        notified = None
        try:
            with db_manager.transaction() as conn:
                loan = conn.execute(
                    "SELECT RecordId FROM user_book WHERE StudentId = ? AND BookId = ? "
                    "AND BorrowState = 1 ORDER BY RecordId LIMIT 1", (sid, bid)).fetchone()
                if loan is None:
                    return False, f"No active loan of book '{bid}' was found for student ID '{sid}'."
                conn.execute(
                    "UPDATE user_book SET BorrowState = 0, ReturnTime = ?, "
                    "UpdateTime = CURRENT_TIMESTAMP WHERE RecordId = ?",
                    (_today_text(), loan["RecordId"]))
                conn.execute("UPDATE book SET NumStorage = NumStorage + 1 WHERE BookId = ?", (bid,))
                recalculate_inventory(conn, bid)
                notified = self._notify_next(conn, bid)
                book = conn.execute(
                    "SELECT BookName, NumStorage FROM book WHERE BookId = ?", (bid,)).fetchone()
        except DatabaseError:
            return False, DB_UNAVAILABLE_MESSAGE
        title = book["BookName"]
        message = (f"Return successful! '{title}' (ID: {bid}) was returned by {sid}. "
                   f"Stock now: {book['NumStorage']}.")
        log_operation("return", sid, f"Returned book {bid} ({title})")
        if notified:
            message += (f" Reservation notice: student {notified} was first in the queue and has "
                        "been notified that the book is available.")
            log_system_event("reservation_notified", f"Student {notified} notified for book {bid}")
        return True, message

    def reserve_book(self, student_id, book_id):
        sid = _clean(student_id)
        bid = _clean(book_id)
        ok, message = validator.validate_student_id(sid)
        if not ok:
            return False, message
        ok, message = validator.validate_book_id(bid)
        if not ok:
            return False, message
        try:
            with db_manager.transaction() as conn:
                if conn.execute("SELECT 1 FROM user WHERE StudentId = ?", (sid,)).fetchone() is None:
                    return False, f"Student ID '{sid}' is not registered."
                book = conn.execute(
                    "SELECT BookName, NumStorage FROM book WHERE BookId = ?", (bid,)).fetchone()
                if book is None:
                    return False, f"Book ID '{bid}' does not exist."
                if book["NumStorage"] > 0:
                    return False, (f"'{book['BookName']}' is currently available "
                                   f"({book['NumStorage']} copies). "
                                   "Please borrow it directly instead of reserving it.")
                existing = conn.execute(
                    "SELECT BookingState FROM user_book WHERE StudentId = ? AND BookId = ? "
                    "AND BookingState > 0", (sid, bid)).fetchone()
                if existing is not None:
                    return False, (f"You are already in the reservation queue for this book "
                                   f"(queue number {existing['BookingState']}).")
                total_copies = book["NumStorage"] + loaned_count(conn, bid)
                queued = queued_count(conn, bid)
                if queued >= total_copies:
                    return False, (f"The reservation queue is full: reservations cannot exceed the "
                                   f"total number of copies ({total_copies}).")
                position = queued + 1
                conn.execute(
                    "INSERT INTO user_book (StudentId, BookId, BorrowTime, BorrowState, BookingState) "
                    "VALUES (?, ?, ?, 0, ?)", (sid, bid, _today_text(), position))
                recalculate_inventory(conn, bid)
        except DatabaseError:
            return False, DB_UNAVAILABLE_MESSAGE
        log_operation("reserve", sid, f"Reserved book {bid}, queue number {position}")
        return True, (f"Reservation successful! '{book['BookName']}' is out of stock. "
                      f"Your queue number is {position}.")

    def cancel_reservation(self, student_id, book_id):
        sid = _clean(student_id)
        bid = _clean(book_id)
        try:
            with db_manager.transaction() as conn:
                row = conn.execute(
                    "SELECT RecordId FROM user_book WHERE StudentId = ? AND BookId = ? "
                    "AND BookingState > 0", (sid, bid)).fetchone()
                if row is None:
                    return False, f"No reservation for book '{bid}' was found for student '{sid}'."
                conn.execute("DELETE FROM user_book WHERE RecordId = ?", (row["RecordId"],))
                renumber_queue(conn, bid)
                recalculate_inventory(conn, bid)
        except DatabaseError:
            return False, DB_UNAVAILABLE_MESSAGE
        log_operation("cancel_reservation", sid, f"Cancelled reservation for book {bid}")
        return True, f"Reservation for book '{bid}' cancelled."

    def get_user_history(self, student_id):
        sid = _clean(student_id)
        rows = self._query(LOAN_SELECT + " WHERE ub.StudentId = ? ORDER BY ub.RecordId DESC", (sid,))
        current, returned, reservations = [], [], []
        for row in rows:
            if row["BookingState"] > 0:
                reservations.append(dict(row))
            elif row["BorrowState"] == 1:
                current.append(_enrich_loan(row))
            else:
                returned.append(dict(row))
        return {"current": current, "returned": returned, "reservations": reservations}

    def get_active_loans(self, student_id=None):
        if student_id:
            rows = self._query(LOAN_SELECT + " WHERE ub.BorrowState = 1 AND ub.StudentId = ? "
                               "ORDER BY ub.BorrowTime", (_clean(student_id),))
        else:
            rows = self._query(LOAN_SELECT + " WHERE ub.BorrowState = 1 ORDER BY ub.BorrowTime")
        return [_enrich_loan(row) for row in rows]

    def get_overdue_loans(self):
        return [loan for loan in self.get_active_loans() if loan.get("Status") == "OVERDUE"]

    def get_all_reservations(self):
        return self._query(LOAN_SELECT + " WHERE ub.BookingState > 0 ORDER BY ub.BookId, ub.BookingState")

    def get_book_circulation(self, book_id):
        bid = _clean(book_id)
        borrowers = [_enrich_loan(row) for row in self._query(
            LOAN_SELECT + " WHERE ub.BookId = ? AND ub.BorrowState = 1 ORDER BY ub.BorrowTime", (bid,))]
        queue = self._query(
            LOAN_SELECT + " WHERE ub.BookId = ? AND ub.BookingState > 0 ORDER BY ub.BookingState", (bid,))
        return {"book": book_service.get_book_by_id(bid), "borrowers": borrowers, "queue": queue}

    def count_active_loans(self):
        rows = self._query("SELECT COUNT(*) AS c FROM user_book WHERE BorrowState = 1")
        return rows[0]["c"] if rows else 0

    def count_reservations(self):
        rows = self._query("SELECT COUNT(*) AS c FROM user_book WHERE BookingState > 0")
        return rows[0]["c"] if rows else 0


borrow_service = BorrowService()
