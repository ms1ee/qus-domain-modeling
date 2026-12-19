"""Circulation service: borrowing, returning, reservation queue and loan records."""
import sqlite3
from datetime import date, timedelta

from config.settings import LOAN_PERIOD_DAYS, MAX_BORROW_LIMIT
from services.auth_service import auth_service
from services.book_service import book_service
from services.circulation_helpers import remove_reservation
from services.errors import SYSTEM_ERROR, BusinessError
from utils.database import db_manager
from utils.logger import log_operation
from utils.validators import validator


class BorrowService:
    def _normalize(self, student_id, book_id):
        sid = (student_id or "").strip()
        bid = (book_id or "").strip()
        valid, message = validator.validate_student_id(sid)
        if not valid:
            return None, None, message
        valid, message = validator.validate_book_id(bid)
        if not valid:
            return None, None, message
        return sid, bid, ""

    @staticmethod
    def _check_session(sid):
        """Authentication check: the caller must be logged in as the student concerned."""
        session = auth_service.current_user
        if session is None:
            return "Please log in before borrowing books."
        if session.get("StudentId") != sid:
            return "You can only borrow books with your own logged-in account."
        return ""

    @staticmethod
    def due_date_of(borrow_time):
        try:
            return date.fromisoformat(str(borrow_time)) + timedelta(days=LOAN_PERIOD_DAYS)
        except ValueError:
            return None

    def borrow_book(self, student_id, book_id):
        """Borrow one copy of a book. Returns (success, message)."""
        sid, bid, err = self._normalize(student_id, book_id)
        if err:
            return False, err
        err = self._check_session(sid)
        if err:
            return False, err
        try:
            with db_manager.transaction() as tx:
                if not tx.query("SELECT StudentId FROM user WHERE StudentId = ?", (sid,)):
                    raise BusinessError("Your account could not be found.")
                books = tx.query("SELECT BookName, NumCanBorrow FROM book WHERE BookId = ?", (bid,))
                if not books:
                    raise BusinessError(f"Book '{bid}' does not exist.")
                book = books[0]
                active = tx.query(
                    "SELECT COUNT(*) AS c FROM user_book WHERE StudentId = ? AND BorrowState = 1", (sid,)
                )[0]["c"]
                if active >= MAX_BORROW_LIMIT:
                    raise BusinessError(
                        f"Borrowing limit reached: the maximum of {MAX_BORROW_LIMIT} books has been reached "
                        "and the limit cannot be exceeded. Return a book before borrowing another."
                    )
                if tx.query(
                    "SELECT id FROM user_book WHERE StudentId = ? AND BookId = ? AND BorrowState = 1",
                    (sid, bid),
                ):
                    raise BusinessError("Duplicate borrowing: you already have a copy of this book on loan.")
                if book["NumCanBorrow"] <= 0:
                    raise BusinessError(
                        "Insufficient stock: no copies are available. You can reserve this book to join the queue."
                    )
                queue = tx.query(
                    "SELECT StudentId FROM user_book WHERE BookId = ? AND BorrowState = 0 "
                    "AND ReturnTime IS NULL AND BookingState > 0 ORDER BY BookingState LIMIT 1",
                    (bid,),
                )
                if queue and queue[0]["StudentId"] != sid:
                    raise BusinessError(
                        "Available copies are held for the user at the front of the reservation queue."
                    )
                if queue:
                    remove_reservation(tx, sid, bid)
                today = date.today()
                tx.update(
                    "INSERT INTO user_book (StudentId, BookId, BorrowTime, ReturnTime, BorrowState, BookingState) "
                    "VALUES (?, ?, ?, NULL, 1, 0)",
                    (sid, bid, today.isoformat()),
                )
                changed = tx.update(
                    "UPDATE book SET NumCanBorrow = NumCanBorrow - 1, UpdateTime = CURRENT_TIMESTAMP "
                    "WHERE BookId = ? AND NumCanBorrow > 0",
                    (bid,),
                )
                if changed != 1:
                    raise BusinessError("Inventory changed during the operation. Please try again.")
                title = book["BookName"]
        except BusinessError as exc:
            return False, str(exc)
        except sqlite3.Error:
            return False, SYSTEM_ERROR
        due = today + timedelta(days=LOAN_PERIOD_DAYS)
        log_operation("borrow", sid, f"book={bid}")
        return True, f"Borrow successful: '{title}' (ID {bid}). Due date: {due.isoformat()}."

    def return_book(self, student_id, book_id):
        """Return one borrowed copy. Returns (success, message)."""
        sid, bid, err = self._normalize(student_id, book_id)
        if err:
            return False, err
        notice = ""
        try:
            with db_manager.transaction() as tx:
                loans = tx.query(
                    "SELECT id, BorrowTime FROM user_book WHERE StudentId = ? AND BookId = ? "
                    "AND BorrowState = 1 ORDER BY id LIMIT 1",
                    (sid, bid),
                )
                if not loans:
                    raise BusinessError("No active loan of this book was found for your account.")
                loan = loans[0]
                titles = tx.query("SELECT BookName FROM book WHERE BookId = ?", (bid,))
                title = titles[0]["BookName"] if titles else bid
                today = date.today()
                tx.update(
                    "UPDATE user_book SET BorrowState = 0, ReturnTime = ?, UpdateTime = CURRENT_TIMESTAMP "
                    "WHERE id = ?",
                    (today.isoformat(), loan["id"]),
                )
                changed = tx.update(
                    "UPDATE book SET NumCanBorrow = NumCanBorrow + 1, UpdateTime = CURRENT_TIMESTAMP "
                    "WHERE BookId = ? AND NumCanBorrow < NumStorage",
                    (bid,),
                )
                if changed != 1:
                    raise BusinessError("Inventory check failed; the return was cancelled.")
                due = self.due_date_of(loan["BorrowTime"])
                if due and today > due:
                    notice += f" The book was returned {(today - due).days} day(s) overdue."
                next_rows = tx.query(
                    "SELECT StudentId FROM user_book WHERE BookId = ? AND BorrowState = 0 "
                    "AND ReturnTime IS NULL AND BookingState > 0 ORDER BY BookingState LIMIT 1",
                    (bid,),
                )
                if next_rows:
                    next_student = next_rows[0]["StudentId"]
                    notice += f" Reservation queue: student {next_student} is next and has been notified."
                    log_operation("reservation_notify", next_student, f"book={bid} available")
        except BusinessError as exc:
            return False, str(exc)
        except sqlite3.Error:
            return False, SYSTEM_ERROR
        log_operation("return", sid, f"book={bid}")
        return True, f"Return successful: '{title}' (ID {bid}).{notice}"

    def reserve_book(self, student_id, book_id):
        """Join the reservation queue for an out-of-stock book. Returns (success, message)."""
        sid, bid, err = self._normalize(student_id, book_id)
        if err:
            return False, err
        try:
            with db_manager.transaction() as tx:
                if not tx.query("SELECT StudentId FROM user WHERE StudentId = ?", (sid,)):
                    raise BusinessError("Your account could not be found.")
                books = tx.query(
                    "SELECT BookName, NumStorage, NumCanBorrow, NumBookinged FROM book WHERE BookId = ?", (bid,)
                )
                if not books:
                    raise BusinessError(f"Book '{bid}' does not exist.")
                book = books[0]
                if book["NumCanBorrow"] > 0:
                    raise BusinessError("Copies are currently available. Please borrow the book directly.")
                if tx.query(
                    "SELECT id FROM user_book WHERE StudentId = ? AND BookId = ? AND BorrowState = 1",
                    (sid, bid),
                ):
                    raise BusinessError("You already have this book on loan.")
                existing = tx.query(
                    "SELECT BookingState FROM user_book WHERE StudentId = ? AND BookId = ? "
                    "AND BorrowState = 0 AND ReturnTime IS NULL AND BookingState > 0",
                    (sid, bid),
                )
                if existing:
                    raise BusinessError(
                        f"You are already in the reservation queue (queue number {existing[0]['BookingState']})."
                    )
                if book["NumBookinged"] >= book["NumStorage"]:
                    raise BusinessError("The reservation queue is full for this book.")
                position = book["NumBookinged"] + 1
                tx.update(
                    "INSERT INTO user_book (StudentId, BookId, BorrowTime, ReturnTime, BorrowState, BookingState) "
                    "VALUES (?, ?, ?, NULL, 0, ?)",
                    (sid, bid, date.today().isoformat(), position),
                )
                tx.update(
                    "UPDATE book SET NumBookinged = NumBookinged + 1, UpdateTime = CURRENT_TIMESTAMP "
                    "WHERE BookId = ?",
                    (bid,),
                )
                title = book["BookName"]
        except BusinessError as exc:
            return False, str(exc)
        except sqlite3.Error:
            return False, SYSTEM_ERROR
        log_operation("reserve", sid, f"book={bid} queue={position}")
        return True, f"Reservation successful for '{title}'. Your queue number is {position}."

    def cancel_reservation(self, student_id, book_id):
        """Cancel the caller's reservation for a book. Returns (success, message)."""
        sid, bid, err = self._normalize(student_id, book_id)
        if err:
            return False, err
        try:
            with db_manager.transaction() as tx:
                if not remove_reservation(tx, sid, bid):
                    raise BusinessError("You have no reservation for this book.")
        except BusinessError as exc:
            return False, str(exc)
        except sqlite3.Error:
            return False, SYSTEM_ERROR
        log_operation("cancel_reservation", sid, f"book={bid}")
        return True, f"Reservation for book {bid} cancelled. The queue has been updated."

    def get_user_records(self, student_id):
        """Return the user's borrowing, reservation and history records grouped by category."""
        sid = (student_id or "").strip()
        rows = db_manager.execute_query(
            "SELECT ub.id, ub.StudentId, ub.BookId, ub.BorrowTime, ub.ReturnTime, ub.BorrowState, "
            "ub.BookingState, b.BookName FROM user_book ub JOIN book b ON b.BookId = ub.BookId "
            "WHERE ub.StudentId = ? ORDER BY ub.id DESC",
            (sid,),
        )
        result = {"borrowing": [], "reservations": [], "history": []}
        today = date.today()
        for row in rows:
            if row["BorrowState"] == 1 and row["ReturnTime"] is None:
                due = self.due_date_of(row["BorrowTime"])
                row["DueDate"] = due.isoformat() if due else "-"
                row["Overdue"] = "YES" if due and today > due else "no"
                result["borrowing"].append(row)
            elif row["ReturnTime"] is None and row["BookingState"] > 0:
                row["QueueNo"] = row["BookingState"]
                result["reservations"].append(row)
            elif row["ReturnTime"] is not None:
                result["history"].append(row)
        return result

    def list_active_loans(self):
        """Return all active loans with due dates and overdue flags."""
        rows = db_manager.execute_query(
            "SELECT ub.StudentId, u.Name, ub.BookId, b.BookName, ub.BorrowTime FROM user_book ub "
            "JOIN user u ON u.StudentId = ub.StudentId JOIN book b ON b.BookId = ub.BookId "
            "WHERE ub.BorrowState = 1 AND ub.ReturnTime IS NULL ORDER BY ub.BorrowTime, ub.id"
        )
        today = date.today()
        for row in rows:
            due = self.due_date_of(row["BorrowTime"])
            row["DueDate"] = due.isoformat() if due else "-"
            row["Overdue"] = "YES" if due and today > due else "no"
        return rows

    def get_book_circulation_status(self, book_id):
        """Return book details with current borrowers, reservation queue and total loans, or None."""
        bid = (book_id or "").strip()
        book = book_service.get_book_by_id(bid)
        if book is None:
            return None
        borrowers = db_manager.execute_query(
            "SELECT ub.StudentId, u.Name, ub.BorrowTime FROM user_book ub JOIN user u ON u.StudentId = ub.StudentId "
            "WHERE ub.BookId = ? AND ub.BorrowState = 1 AND ub.ReturnTime IS NULL ORDER BY ub.BorrowTime",
            (bid,),
        )
        queue = db_manager.execute_query(
            "SELECT ub.BookingState AS QueueNo, ub.StudentId, u.Name FROM user_book ub "
            "JOIN user u ON u.StudentId = ub.StudentId WHERE ub.BookId = ? AND ub.BorrowState = 0 "
            "AND ub.ReturnTime IS NULL AND ub.BookingState > 0 ORDER BY ub.BookingState",
            (bid,),
        )
        total = db_manager.execute_query(
            "SELECT COUNT(*) AS c FROM user_book WHERE BookId = ? AND (BorrowState = 1 OR ReturnTime IS NOT NULL)",
            (bid,),
        )
        return {
            "book": book,
            "borrowers": borrowers,
            "queue": queue,
            "times_borrowed": total[0]["c"] if total else 0,
        }


borrow_service = BorrowService()
