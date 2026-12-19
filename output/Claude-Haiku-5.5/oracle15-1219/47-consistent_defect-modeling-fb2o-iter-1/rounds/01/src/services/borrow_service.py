"""Circulation service: borrowing, returning, reservations and circulation queries."""
from datetime import date, timedelta

from config.settings import (LOAN_PERIOD_DAYS, MAX_BORROW_ADMIN, MAX_BORROW_REGULAR,
                             MAX_COPIES_PER_USER)
from models.entities import Book
from services.auth_service import auth_service
from utils.database import db_manager, db_safe
from utils.logger import get_current_operator, log_operation, log_system_event
from utils.validators import validator


def _annotate_loan(row):
    """Add DueDate and Overdue fields to an active loan row."""
    due = date.fromisoformat(row["BorrowTime"]) + timedelta(days=LOAN_PERIOD_DAYS)
    row["DueDate"] = due.isoformat()
    row["Overdue"] = date.today() > due
    return row


class BorrowService:
    """Implements borrowing, returning and reservation queues inside transactions."""

    @staticmethod
    def _scalar(conn, sql, params=()):
        return conn.execute(sql, params).fetchone()[0]

    @staticmethod
    def _renumber_queue(conn, book_id):
        rows = conn.execute(
            "SELECT RecordId FROM user_book WHERE BookId = ? AND BorrowState = 0 "
            "AND BookingState > 0 ORDER BY BookingState, RecordId", (book_id,)).fetchall()
        for position, row in enumerate(rows, start=1):
            conn.execute("UPDATE user_book SET BookingState = ? WHERE RecordId = ?",
                         (position, row["RecordId"]))

    @db_safe(kind="msg")
    def borrow_book(self, student_id, book_id):
        """Borrow one copy of a book. The user must be logged in and may only borrow
        under their own student ID (administrators may act for any student ID)."""
        current = auth_service.current_user
        if current is None:
            return False, "Please log in before borrowing a book."
        sid = (student_id or "").strip()
        bid = (book_id or "").strip()
        ok, err = validator.validate_student_id(sid)
        if not ok:
            return False, err
        if not current.is_administrator and sid != current.student_id:
            return False, "You can only borrow books under your own student ID."
        if not bid:
            return False, "Book ID cannot be empty."
        today = date.today()
        with db_manager.transaction() as conn:
            user = conn.execute("SELECT * FROM user WHERE StudentId = ?", (sid,)).fetchone()
            if user is None:
                return False, f"Student ID '{sid}' is not registered. Please register first."
            book = conn.execute("SELECT * FROM book WHERE BookId = ?", (bid,)).fetchone()
            if book is None:
                return False, f"Book '{bid}' does not exist."
            if book["NumCanBorrow"] <= 0:
                return False, (f"Insufficient stock: '{book['BookName']}' has no copies available. "
                               "You may reserve it instead.")
            same_copies = self._scalar(
                conn, "SELECT COUNT(*) FROM user_book WHERE StudentId = ? AND BookId = ? "
                      "AND BorrowState = 1", (sid, bid))
            if same_copies >= MAX_COPIES_PER_USER:
                return False, (f"This book has already been borrowed by the current user "
                               f"({same_copies} active copy). Duplicate borrowing is not allowed.")
            limit = MAX_BORROW_ADMIN if user["IsAdmin"] else MAX_BORROW_REGULAR
            active = self._scalar(
                conn, "SELECT COUNT(*) FROM user_book WHERE StudentId = ? AND BorrowState = 1",
                (sid,))
            if active >= limit:
                return False, (f"Borrowing limit reached ({active}/{limit}). "
                               "Please return a book before borrowing another.")
            own = conn.execute(
                "SELECT RecordId FROM user_book WHERE StudentId = ? AND BookId = ? "
                "AND BorrowState = 0 AND BookingState > 0", (sid, bid)).fetchone()
            others = self._scalar(
                conn, "SELECT COUNT(*) FROM user_book WHERE BookId = ? AND BorrowState = 0 "
                      "AND BookingState > 0 AND StudentId <> ?", (bid, sid))
            if book["NumCanBorrow"] <= others:
                return False, "All available copies are reserved by other users in the queue."
            if own is not None:
                conn.execute("DELETE FROM user_book WHERE RecordId = ?", (own["RecordId"],))
                conn.execute("UPDATE book SET NumBookinged = NumBookinged - 1 WHERE BookId = ?",
                             (bid,))
                self._renumber_queue(conn, bid)
            conn.execute(
                "INSERT INTO user_book (StudentId, BookId, BorrowTime, ReturnTime, BorrowState, "
                "BookingState) VALUES (?, ?, ?, NULL, 1, 0)", (sid, bid, today.isoformat()))
            conn.execute("UPDATE book SET NumCanBorrow = NumCanBorrow - 1, "
                         "UpdateTime = CURRENT_TIMESTAMP WHERE BookId = ?", (bid,))
            title = book["BookName"]
        due = (today + timedelta(days=LOAN_PERIOD_DAYS)).isoformat()
        log_operation("BOOK_BORROW", sid, f"book={bid} borrow_time={today.isoformat()} due={due}")
        return True, (f"Borrow successful! '{title}' borrowed on {today.isoformat()}. "
                      f"Due date: {due}.")

    @db_safe(kind="msg")
    def return_book(self, student_id, book_id):
        """Return one borrowed copy and process the reservation queue."""
        sid = (student_id or "").strip()
        bid = (book_id or "").strip()
        if not sid or not bid:
            return False, "Student ID and book ID are required."
        today = date.today()
        with db_manager.transaction() as conn:
            loan = conn.execute(
                "SELECT * FROM user_book WHERE StudentId = ? AND BookId = ? AND BorrowState = 1 "
                "ORDER BY RecordId LIMIT 1", (sid, bid)).fetchone()
            if loan is None:
                return False, "No active loan of this book was found for this student ID."
            book = conn.execute("SELECT BookName FROM book WHERE BookId = ?", (bid,)).fetchone()
            conn.execute("UPDATE user_book SET BorrowState = 0, ReturnTime = ?, "
                         "UpdateTime = CURRENT_TIMESTAMP WHERE RecordId = ?",
                         (today.isoformat(), loan["RecordId"]))
            conn.execute("UPDATE book SET NumCanBorrow = NumCanBorrow + 1, "
                         "UpdateTime = CURRENT_TIMESTAMP WHERE BookId = ?", (bid,))
            pending = self._scalar(
                conn, "SELECT COUNT(*) FROM user_book WHERE BookId = ? AND BorrowState = 0 "
                      "AND BookingState > 0", (bid,))
            next_row = conn.execute(
                "SELECT StudentId FROM user_book WHERE BookId = ? AND BorrowState = 0 "
                "AND BookingState > 0 ORDER BY BookingState, RecordId LIMIT 1",
                (bid,)).fetchone()
            title = book["BookName"] if book else bid
        late_days = (today - date.fromisoformat(loan["BorrowTime"])).days - LOAN_PERIOD_DAYS
        message = f"Return successful! '{title}' returned on {today.isoformat()}."
        if late_days > 0:
            message += f" Note: returned {late_days} day(s) overdue."
        if pending and next_row is not None:
            message += (f" {pending} reservation(s) waiting; next in queue: "
                        f"{next_row['StudentId']} (notified).")
            log_system_event("RESERVATION_NOTICE",
                             f"book={bid} next_student={next_row['StudentId']}")
        log_operation("BOOK_RETURN", sid, f"book={bid} return_time={today.isoformat()}")
        return True, message

    @db_safe(kind="msg")
    def reserve_book(self, student_id, book_id):
        """Join the reservation queue for a book that is currently out of stock."""
        sid = (student_id or "").strip()
        bid = (book_id or "").strip()
        ok, err = validator.validate_student_id(sid)
        if not ok:
            return False, err
        if not bid:
            return False, "Book ID cannot be empty."
        today = date.today().isoformat()
        with db_manager.transaction() as conn:
            user = conn.execute("SELECT StudentId FROM user WHERE StudentId = ?", (sid,)).fetchone()
            if user is None:
                return False, f"Student ID '{sid}' is not registered."
            book = conn.execute("SELECT * FROM book WHERE BookId = ?", (bid,)).fetchone()
            if book is None:
                return False, f"Book '{bid}' does not exist."
            pending_total = self._scalar(
                conn, "SELECT COUNT(*) FROM user_book WHERE BookId = ? AND BorrowState = 0 "
                      "AND BookingState > 0", (bid,))
            if book["NumCanBorrow"] > pending_total:
                return False, ("This book is currently available. Please borrow it directly "
                               "instead of reserving it.")
            if book["NumStorage"] <= 0:
                return False, "This book has no copies in stock; reservations are not possible."
            dup = conn.execute(
                "SELECT BookingState FROM user_book WHERE StudentId = ? AND BookId = ? "
                "AND BorrowState = 0 AND BookingState > 0", (sid, bid)).fetchone()
            if dup is not None:
                return False, (f"You are already in the reservation queue for this book "
                               f"(position {dup['BookingState']}).")
            if book["NumBookinged"] >= book["NumStorage"]:
                return False, "The reservation queue is full for this book."
            position = pending_total + 1
            conn.execute(
                "INSERT INTO user_book (StudentId, BookId, BorrowTime, ReturnTime, BorrowState, "
                "BookingState) VALUES (?, ?, ?, NULL, 0, ?)", (sid, bid, today, position))
            conn.execute("UPDATE book SET NumBookinged = NumBookinged + 1, "
                         "UpdateTime = CURRENT_TIMESTAMP WHERE BookId = ?", (bid,))
            title = book["BookName"]
        log_operation("BOOK_RESERVE", sid, f"book={bid} queue_position={position}")
        return True, (f"Reservation successful! You are number {position} in the queue "
                      f"for '{title}'.")

    @db_safe(kind="msg")
    def cancel_reservation(self, student_id, book_id):
        """Remove a user from the reservation queue."""
        sid = (student_id or "").strip()
        bid = (book_id or "").strip()
        with db_manager.transaction() as conn:
            rec = conn.execute(
                "SELECT RecordId FROM user_book WHERE StudentId = ? AND BookId = ? "
                "AND BorrowState = 0 AND BookingState > 0", (sid, bid)).fetchone()
            if rec is None:
                return False, "No reservation was found for this student ID and book."
            conn.execute("DELETE FROM user_book WHERE RecordId = ?", (rec["RecordId"],))
            conn.execute("UPDATE book SET NumBookinged = NumBookinged - 1 WHERE BookId = ?",
                         (bid,))
            self._renumber_queue(conn, bid)
        log_operation("BOOK_RESERVE_CANCEL", sid, f"book={bid}")
        return True, "Reservation cancelled successfully."

    @db_safe(kind="none")
    def get_user_circulation(self, student_id):
        """Return currently borrowed items, reservations and past records for a user."""
        sid = (student_id or "").strip()
        rows = db_manager.execute_query(
            "SELECT ub.RecordId, ub.StudentId, ub.BookId, ub.BorrowTime, ub.ReturnTime, "
            "ub.BorrowState, ub.BookingState, b.BookName, b.Auth FROM user_book ub "
            "LEFT JOIN book b ON ub.BookId = b.BookId WHERE ub.StudentId = ? "
            "ORDER BY ub.RecordId DESC", (sid,))
        borrowed, reservations, history = [], [], []
        for row in rows:
            row["BookName"] = row["BookName"] or "(deleted book)"
            if row["BorrowState"]:
                borrowed.append(_annotate_loan(row))
            elif row["BookingState"] > 0:
                reservations.append(row)
            else:
                history.append(row)
        return {"borrowed": borrowed, "reservations": reservations, "history": history}

    @db_safe(kind="none")
    def get_book_status(self, book_id):
        """Return book details with current loans and the reservation queue."""
        bid = (book_id or "").strip()
        rows = db_manager.execute_query("SELECT * FROM book WHERE BookId = ?", (bid,))
        if not rows:
            return None
        loans = db_manager.execute_query(
            "SELECT ub.StudentId, u.Name, ub.BorrowTime FROM user_book ub "
            "JOIN user u ON u.StudentId = ub.StudentId "
            "WHERE ub.BookId = ? AND ub.BorrowState = 1 ORDER BY ub.BorrowTime", (bid,))
        queue = db_manager.execute_query(
            "SELECT ub.BookingState AS Queue, ub.StudentId, u.Name FROM user_book ub "
            "JOIN user u ON u.StudentId = ub.StudentId "
            "WHERE ub.BookId = ? AND ub.BorrowState = 0 AND ub.BookingState > 0 "
            "ORDER BY ub.BookingState", (bid,))
        return {"book": Book.from_row(rows[0]),
                "loans": [_annotate_loan(r) for r in loans],
                "queue": queue}

    @db_safe(kind="list")
    def get_all_active_loans(self):
        rows = db_manager.execute_query(
            "SELECT ub.StudentId, u.Name, ub.BookId, b.BookName, ub.BorrowTime "
            "FROM user_book ub JOIN user u ON u.StudentId = ub.StudentId "
            "JOIN book b ON b.BookId = ub.BookId WHERE ub.BorrowState = 1 "
            "ORDER BY ub.BorrowTime, ub.RecordId")
        return [_annotate_loan(r) for r in rows]

    @db_safe(kind="list")
    def get_overdue_loans(self):
        return [r for r in self.get_all_active_loans() if r["Overdue"]]

    @db_safe(kind="list")
    def get_reservation_queue(self):
        return db_manager.execute_query(
            "SELECT ub.BookId, b.BookName, ub.BookingState AS Queue, ub.StudentId, u.Name "
            "FROM user_book ub JOIN user u ON u.StudentId = ub.StudentId "
            "JOIN book b ON b.BookId = ub.BookId WHERE ub.BorrowState = 0 "
            "AND ub.BookingState > 0 ORDER BY ub.BookId, ub.BookingState")


borrow_service = BorrowService()
