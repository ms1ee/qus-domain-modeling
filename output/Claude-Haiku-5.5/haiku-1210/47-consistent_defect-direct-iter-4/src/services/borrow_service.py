"""Circulation services: borrowing, returning, reservations and personal history."""
from datetime import date, datetime, timedelta

from config.settings import (LOAN_PERIOD_DAYS, MAX_BORROW_ADMIN, MAX_BORROW_REGULAR,
                             MAX_COPIES_PER_USER)
from services.book_service import book_service
from services.user_service import user_service
from utils.database import BusinessRuleError, DatabaseError, db_manager
from utils.logger import log_operation, log_system_event
from utils.validators import validator


def _text(value):
    return "" if value is None else str(value).strip()


def _due_date(borrow_text):
    borrowed = datetime.strptime(borrow_text, "%Y-%m-%d").date()
    return borrowed + timedelta(days=LOAN_PERIOD_DAYS)


def is_overdue(borrow_text, today=None):
    """True when the loan period that started on ``borrow_text`` has expired."""
    today = today or date.today()
    return today > _due_date(borrow_text)


class BorrowService:
    """Borrow, return and reservation operations with transactional integrity."""

    @staticmethod
    def borrow_limit_for(user):
        if user and int(user.get("IsAdmin") or 0) == 1:
            return MAX_BORROW_ADMIN
        return MAX_BORROW_REGULAR

    @staticmethod
    def _renumber_queue(tx, book_id):
        """Keep reservation queue positions contiguous (1..N)."""
        rows = tx.query(
            "SELECT LoanId FROM user_book WHERE BookId = ? AND BookingState > 0 "
            "ORDER BY BookingState, LoanId", (book_id,))
        for position, row in enumerate(rows, start=1):
            tx.update("UPDATE user_book SET BookingState = ? WHERE LoanId = ?",
                      (position, row["LoanId"]))

    def _validate_ids(self, student_id, book_id):
        sid = _text(student_id)
        bid = _text(book_id)
        ok, msg = validator.validate_student_id(sid)
        if not ok:
            return None, None, msg
        if not bid:
            return None, None, "Book ID cannot be empty."
        return sid, bid, ""

    def borrow_book(self, student_id, book_id):
        """Borrow one copy of a book. Returns (success, message)."""
        sid, bid, error = self._validate_ids(student_id, book_id)
        if error:
            return False, error
        user = user_service.get_user_by_id(sid)
        if user is None:
            return False, "This student ID is not registered. Please register first."
        limit = self.borrow_limit_for(user)
        today = date.today().isoformat()
        try:
            with db_manager.transaction() as tx:
                books = tx.query("SELECT BookName, NumStorage, NumCanBorrow, NumBookinged "
                                 "FROM book WHERE BookId = ?", (bid,))
                if not books:
                    raise BusinessRuleError("Book not found. Please check the book ID.")
                book = books[0]
                title = book["BookName"]

                holds = tx.query("SELECT LoanId, BookingState FROM user_book "
                                 "WHERE StudentId = ? AND BookId = ? AND BookingState > 0", (sid, bid))
                same_book = tx.query("SELECT COUNT(*) AS cnt FROM user_book "
                                     "WHERE StudentId = ? AND BookId = ? AND BorrowState = 1",
                                     (sid, bid))[0]["cnt"]
                if same_book >= MAX_COPIES_PER_USER:
                    raise BusinessRuleError(
                        f"This book has already been borrowed by you ({same_book} copies; "
                        f"the maximum is {MAX_COPIES_PER_USER}).")

                total = tx.query("SELECT COUNT(*) AS cnt FROM user_book "
                                 "WHERE StudentId = ? AND BorrowState = 1", (sid,))[0]["cnt"]
                if total >= limit:
                    raise BusinessRuleError(f"Borrowing limit reached: you may hold at most {limit} books.")

                if book["NumCanBorrow"] <= 0:
                    raise BusinessRuleError(
                        "Insufficient stock: no copies of this book are available. You can reserve it instead.")

                if holds:
                    position = holds[0]["BookingState"]
                    ahead = position - 1
                else:
                    position = None
                    ahead = book["NumBookinged"]
                if book["NumCanBorrow"] <= ahead:
                    if position is not None:
                        raise BusinessRuleError(
                            f"Available copies are for users ahead of you in the reservation queue "
                            f"(your position: {position}).")
                    raise BusinessRuleError(
                        "All available copies are reserved for users in the queue. You can reserve this book instead.")

                if holds:
                    tx.update("UPDATE user_book SET BorrowState = 1, BookingState = 0, BorrowTime = ?, "
                              "ReturnTime = NULL, UpdateTime = CURRENT_TIMESTAMP WHERE LoanId = ?",
                              (today, holds[0]["LoanId"]))
                    tx.update("UPDATE book SET NumCanBorrow = NumCanBorrow - 1, "
                              "NumBookinged = NumBookinged - 1, UpdateTime = CURRENT_TIMESTAMP "
                              "WHERE BookId = ?", (bid,))
                    self._renumber_queue(tx, bid)
                else:
                    tx.update("INSERT INTO user_book (StudentId, BookId, BorrowTime, ReturnTime, "
                              "BorrowState, BookingState, CreateTime, UpdateTime) "
                              "VALUES (?, ?, ?, NULL, 1, 0, CURRENT_TIMESTAMP, CURRENT_TIMESTAMP)",
                              (sid, bid, today))
                    tx.update("UPDATE book SET NumCanBorrow = NumCanBorrow - 1, "
                              "UpdateTime = CURRENT_TIMESTAMP WHERE BookId = ?", (bid,))
        except (BusinessRuleError, DatabaseError) as exc:
            return False, str(exc)
        due = _due_date(today).isoformat()
        log_operation("BORROW", sid, f"borrowed book {bid} '{title}', due {due}")
        return True, f"Book '{title}' borrowed successfully. Borrow date: {today}; due date: {due}."

    def return_book(self, student_id, book_id):
        """Return one borrowed copy and process the reservation queue. Returns (success, message)."""
        sid, bid, error = self._validate_ids(student_id, book_id)
        if error:
            return False, error
        today = date.today()
        try:
            with db_manager.transaction() as tx:
                loans = tx.query("SELECT LoanId, BorrowTime FROM user_book WHERE StudentId = ? "
                                 "AND BookId = ? AND BorrowState = 1 ORDER BY BorrowTime, LoanId LIMIT 1",
                                 (sid, bid))
                if not loans:
                    raise BusinessRuleError("No active loan of this book was found for this student ID.")
                books = tx.query("SELECT BookName, NumStorage, NumCanBorrow FROM book WHERE BookId = ?", (bid,))
                if not books:
                    raise BusinessRuleError("Book record not found.")
                book = books[0]
                tx.update("UPDATE user_book SET BorrowState = 0, ReturnTime = ?, "
                          "UpdateTime = CURRENT_TIMESTAMP WHERE LoanId = ?",
                          (today.isoformat(), loans[0]["LoanId"]))
                tx.update("UPDATE book SET NumCanBorrow = ?, UpdateTime = CURRENT_TIMESTAMP WHERE BookId = ?",
                          (min(book["NumCanBorrow"] + 1, book["NumStorage"]), bid))
                next_rows = tx.query("SELECT StudentId FROM user_book WHERE BookId = ? AND BookingState > 0 "
                                     "ORDER BY BookingState, LoanId LIMIT 1", (bid,))
                next_student = next_rows[0]["StudentId"] if next_rows else None
                overdue = is_overdue(loans[0]["BorrowTime"], today)
                title = book["BookName"]
        except (BusinessRuleError, DatabaseError) as exc:
            return False, str(exc)
        notes = ""
        if overdue:
            notes += " The book was returned after its due date (overdue)."
        if next_student:
            notes += f" Reserved user {next_student} (first in queue) has been notified that the book is available."
            log_system_event("RESERVATION_NOTIFY", f"book={bid} notified_student={next_student}")
        log_operation("RETURN", sid, f"returned book {bid}")
        return True, f"Book '{title}' returned successfully on {today.isoformat()}.{notes}"

    def reserve_book(self, student_id, book_id):
        """Join the reservation queue for an out-of-stock book. Returns (success, message)."""
        sid, bid, error = self._validate_ids(student_id, book_id)
        if error:
            return False, error
        if user_service.get_user_by_id(sid) is None:
            return False, "This student ID is not registered. Please register first."
        today = date.today().isoformat()
        try:
            with db_manager.transaction() as tx:
                books = tx.query("SELECT BookName, NumStorage, NumCanBorrow, NumBookinged "
                                 "FROM book WHERE BookId = ?", (bid,))
                if not books:
                    raise BusinessRuleError("Book not found. Please check the book ID.")
                book = books[0]
                if tx.query("SELECT 1 AS x FROM user_book WHERE StudentId = ? AND BookId = ? "
                            "AND BookingState > 0", (sid, bid)):
                    raise BusinessRuleError("You are already in the reservation queue for this book.")
                if book["NumCanBorrow"] > book["NumBookinged"]:
                    raise BusinessRuleError("Copies are currently available. Please borrow the book instead.")
                if book["NumBookinged"] >= book["NumStorage"]:
                    raise BusinessRuleError(
                        f"The reservation queue is full (maximum {book['NumStorage']} reservations).")
                position = book["NumBookinged"] + 1
                tx.update("INSERT INTO user_book (StudentId, BookId, BorrowTime, ReturnTime, BorrowState, "
                          "BookingState, CreateTime, UpdateTime) "
                          "VALUES (?, ?, ?, NULL, 0, ?, CURRENT_TIMESTAMP, CURRENT_TIMESTAMP)",
                          (sid, bid, today, position))
                tx.update("UPDATE book SET NumBookinged = NumBookinged + 1, UpdateTime = CURRENT_TIMESTAMP "
                          "WHERE BookId = ?", (bid,))
                title = book["BookName"]
        except (BusinessRuleError, DatabaseError) as exc:
            return False, str(exc)
        log_operation("RESERVE", sid, f"reserved book {bid}, queue number {position}")
        return True, f"Reservation successful for '{title}'. Your queue number is {position}."

    def cancel_reservation(self, student_id, book_id):
        """Leave the reservation queue. Returns (success, message)."""
        sid, bid, error = self._validate_ids(student_id, book_id)
        if error:
            return False, error
        try:
            with db_manager.transaction() as tx:
                holds = tx.query("SELECT LoanId FROM user_book WHERE StudentId = ? AND BookId = ? "
                                 "AND BookingState > 0", (sid, bid))
                if not holds:
                    raise BusinessRuleError("You have no reservation for this book.")
                tx.update("DELETE FROM user_book WHERE LoanId = ?", (holds[0]["LoanId"],))
                tx.update("UPDATE book SET NumBookinged = NumBookinged - 1, UpdateTime = CURRENT_TIMESTAMP "
                          "WHERE BookId = ?", (bid,))
                self._renumber_queue(tx, bid)
        except (BusinessRuleError, DatabaseError) as exc:
            return False, str(exc)
        log_operation("RESERVE_CANCEL", sid, f"cancelled reservation for book {bid}")
        return True, "Your reservation has been cancelled."

    def get_user_history(self, student_id):
        """Return {'current': [...], 'reservations': [...], 'past': [...]} for a user."""
        result = {"current": [], "reservations": [], "past": []}
        try:
            rows = db_manager.execute_query(
                "SELECT ub.LoanId, ub.BookId, b.BookName, b.Auth, ub.BorrowTime, ub.ReturnTime, "
                "ub.BorrowState, ub.BookingState FROM user_book ub JOIN book b ON b.BookId = ub.BookId "
                "WHERE ub.StudentId = ? ORDER BY ub.BorrowTime, ub.LoanId", (_text(student_id),))
        except DatabaseError:
            return result
        for row in rows:
            if row["BookingState"] and row["BookingState"] > 0:
                result["reservations"].append(row)
            elif row["BorrowState"] == 1:
                row["due_date"] = _due_date(row["BorrowTime"]).isoformat()
                row["overdue"] = is_overdue(row["BorrowTime"])
                result["current"].append(row)
            elif row["ReturnTime"]:
                result["past"].append(row)
        return result

    def get_book_status(self, book_id):
        """Detailed book information with current loans and the reservation queue."""
        bid = _text(book_id)
        book = book_service.get_book_by_id(bid)
        if book is None:
            return None
        try:
            loans = db_manager.execute_query(
                "SELECT ub.StudentId, u.Name, ub.BorrowTime FROM user_book ub "
                "JOIN user u ON u.StudentId = ub.StudentId "
                "WHERE ub.BookId = ? AND ub.BorrowState = 1 ORDER BY ub.BorrowTime, ub.LoanId", (bid,))
            queue = db_manager.execute_query(
                "SELECT ub.BookingState AS position, ub.StudentId, u.Name FROM user_book ub "
                "JOIN user u ON u.StudentId = ub.StudentId "
                "WHERE ub.BookId = ? AND ub.BookingState > 0 ORDER BY ub.BookingState", (bid,))
        except DatabaseError:
            return None
        for loan in loans:
            loan["due_date"] = _due_date(loan["BorrowTime"]).isoformat()
            loan["state"] = "OVERDUE" if is_overdue(loan["BorrowTime"]) else "On loan"
        return {"book": book, "loans": loans, "queue": queue}

    def list_active_loans(self):
        """All currently borrowed copies (for circulation management)."""
        try:
            rows = db_manager.execute_query(
                "SELECT ub.StudentId, u.Name, ub.BookId, b.BookName, ub.BorrowTime FROM user_book ub "
                "JOIN user u ON u.StudentId = ub.StudentId JOIN book b ON b.BookId = ub.BookId "
                "WHERE ub.BorrowState = 1 ORDER BY ub.BorrowTime, ub.LoanId")
        except DatabaseError:
            return []
        for row in rows:
            row["due_date"] = _due_date(row["BorrowTime"]).isoformat()
            row["state"] = "OVERDUE" if is_overdue(row["BorrowTime"]) else "On loan"
        return rows


borrow_service = BorrowService()
