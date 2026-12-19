"""Circulation: borrowing, returning, reserving and circulation status queries."""
import sqlite3
from datetime import date, timedelta

from config.settings import LOAN_PERIOD_DAYS, MAX_BORROW_ADMIN, MAX_BORROW_REGULAR
from services.errors import BusinessRuleError
from utils.database import db_manager, query_in, update_in
from utils.logger import log_error, log_operation
from utils.validators import validator

MAX_COPIES_PER_USER = 2


class BorrowService:
    """Business rules for loans and reservations. All writes run inside transactions."""

    @staticmethod
    def _due_date(borrow_time):
        try:
            return date.fromisoformat(str(borrow_time)) + timedelta(days=LOAN_PERIOD_DAYS)
        except ValueError:
            return None

    def borrow_book(self, student_id, book_id):
        """Borrow one copy. Returns (bool success, str message)."""
        valid, error = validator.validate_student_id(student_id)
        if not valid:
            return False, error
        valid, error = validator.validate_book_id(book_id)
        if not valid:
            return False, error
        sid = str(student_id).strip()
        bid = str(book_id).strip()
        today = date.today()
        try:
            with db_manager.transaction() as conn:
                users = query_in(conn, "SELECT StudentId, IsAdmin FROM user WHERE StudentId = ?", (sid,))
                if not users:
                    raise BusinessRuleError(f"Student ID '{sid}' is not registered.")
                books = query_in(conn, "SELECT BookName, NumCanBorrow FROM book WHERE BookId = ?", (bid,))
                if not books:
                    raise BusinessRuleError(f"Book ID '{bid}' does not exist.")
                title = books[0]["BookName"]
                if books[0]["NumCanBorrow"] <= 0:
                    raise BusinessRuleError(
                        f"Insufficient stock: '{title}' is out of stock. You can reserve it instead.")
                same_copies = query_in(
                    conn,
                    "SELECT COUNT(*) AS total FROM user_book WHERE StudentId = ? AND BookId = ? AND BorrowState = 1",
                    (sid, bid))[0]["total"]
                if same_copies >= MAX_COPIES_PER_USER:
                    raise BusinessRuleError(
                        f"'{title}' has already been borrowed by you ({same_copies} copies, "
                        f"maximum {MAX_COPIES_PER_USER}). Return a copy before borrowing again.")
                limit = MAX_BORROW_ADMIN if users[0]["IsAdmin"] == 1 else MAX_BORROW_REGULAR
                active = query_in(
                    conn,
                    "SELECT COUNT(*) AS total FROM user_book WHERE StudentId = ? AND BorrowState = 1",
                    (sid,))[0]["total"]
                if active >= limit:
                    raise BusinessRuleError(
                        f"Borrowing limit reached: at most {limit} books can be borrowed "
                        f"({active} currently borrowed).")
                update_in(conn,
                          "INSERT INTO user_book (StudentId, BookId, BorrowTime, ReturnTime, BorrowState, BookingState) "
                          "VALUES (?, ?, ?, NULL, 1, 0)",
                          (sid, bid, today.isoformat()))
                update_in(conn,
                          "UPDATE book SET NumCanBorrow = NumCanBorrow - 1, UpdateTime = CURRENT_TIMESTAMP "
                          "WHERE BookId = ?", (bid,))
        except BusinessRuleError as exc:
            return False, str(exc)
        except sqlite3.Error as exc:
            log_error("borrow_book", str(exc))
            return False, "Borrowing failed due to a database error. Please try again later."
        due = today + timedelta(days=LOAN_PERIOD_DAYS)
        log_operation("borrow_book", sid, f"borrowed book {bid}")
        return True, f"Borrowing successful! '{title}' borrowed on {today.isoformat()}. Due date: {due.isoformat()}."

    def _assign_next_reservation(self, conn, book_id, today_text):
        """Give the freed copy to the first reservation in the queue. Returns the student ID or None."""
        head_rows = query_in(
            conn,
            "SELECT RecordId, StudentId FROM user_book WHERE BookId = ? AND BorrowState = 0 "
            "AND BookingState > 0 ORDER BY BookingState, RecordId LIMIT 1",
            (book_id,))
        if not head_rows:
            return None
        head = head_rows[0]
        update_in(conn,
                  "UPDATE user_book SET BorrowState = 1, BookingState = 0, BorrowTime = ?, ReturnTime = NULL, "
                  "UpdateTime = CURRENT_TIMESTAMP WHERE RecordId = ?",
                  (today_text, head["RecordId"]))
        update_in(conn,
                  "UPDATE book SET NumCanBorrow = NumCanBorrow - 1, NumBookinged = NumBookinged - 1, "
                  "UpdateTime = CURRENT_TIMESTAMP WHERE BookId = ?", (book_id,))
        return head["StudentId"]

    def return_book(self, student_id, book_id):
        """Return one copy. Automatically allocates the copy to the next reservation.
        Returns (bool success, str message)."""
        valid, error = validator.validate_student_id(student_id)
        if not valid:
            return False, error
        valid, error = validator.validate_book_id(book_id)
        if not valid:
            return False, error
        sid = str(student_id).strip()
        bid = str(book_id).strip()
        today_text = date.today().isoformat()
        next_student = None
        try:
            with db_manager.transaction() as conn:
                loans = query_in(
                    conn,
                    "SELECT RecordId FROM user_book WHERE StudentId = ? AND BookId = ? AND BorrowState = 1 "
                    "ORDER BY BorrowTime, RecordId LIMIT 1",
                    (sid, bid))
                if not loans:
                    raise BusinessRuleError("No active loan of this book was found for this student ID.")
                update_in(conn,
                          "UPDATE user_book SET BorrowState = 0, ReturnTime = ?, UpdateTime = CURRENT_TIMESTAMP "
                          "WHERE RecordId = ?",
                          (today_text, loans[0]["RecordId"]))
                update_in(conn,
                          "UPDATE book SET NumCanBorrow = NumCanBorrow + 1, UpdateTime = CURRENT_TIMESTAMP "
                          "WHERE BookId = ?", (bid,))
                next_student = self._assign_next_reservation(conn, bid, today_text)
        except BusinessRuleError as exc:
            return False, str(exc)
        except sqlite3.Error as exc:
            log_error("return_book", str(exc))
            return False, "Return failed due to a database error. Please try again later."
        message = f"Return successful! Return time recorded as {today_text}."
        if next_student:
            message += f" The copy has been allocated to the next reservation (Student ID: {next_student})."
        log_operation("return_book", sid, f"returned book {bid}")
        return True, message

    def reserve_book(self, student_id, book_id):
        """Join the reservation queue for an out-of-stock book. Returns (bool success, str message)
        where the message includes the queue number."""
        valid, error = validator.validate_student_id(student_id)
        if not valid:
            return False, error
        valid, error = validator.validate_book_id(book_id)
        if not valid:
            return False, error
        sid = str(student_id).strip()
        bid = str(book_id).strip()
        queue_no = 0
        title = ""
        try:
            with db_manager.transaction() as conn:
                users = query_in(conn, "SELECT StudentId FROM user WHERE StudentId = ?", (sid,))
                if not users:
                    raise BusinessRuleError(f"Student ID '{sid}' is not registered.")
                books = query_in(conn,
                                 "SELECT BookName, NumStorage, NumCanBorrow, NumBookinged FROM book WHERE BookId = ?",
                                 (bid,))
                if not books:
                    raise BusinessRuleError(f"Book ID '{bid}' does not exist.")
                book = books[0]
                title = book["BookName"]
                if book["NumCanBorrow"] > 0:
                    raise BusinessRuleError(
                        f"'{title}' is currently available. Please borrow it instead of reserving it.")
                existing = query_in(
                    conn,
                    "SELECT COUNT(*) AS total FROM user_book WHERE StudentId = ? AND BookId = ? "
                    "AND BorrowState = 0 AND BookingState > 0",
                    (sid, bid))[0]["total"]
                if existing:
                    raise BusinessRuleError(f"You are already in the reservation queue for '{title}'.")
                if book["NumBookinged"] >= book["NumStorage"]:
                    raise BusinessRuleError(
                        "The reservation queue for this book is full (reservations cannot exceed stock).")
                max_queue = query_in(
                    conn,
                    "SELECT COALESCE(MAX(BookingState), 0) AS m FROM user_book WHERE BookId = ? AND BorrowState = 0",
                    (bid,))[0]["m"]
                queue_no = max_queue + 1
                update_in(conn,
                          "INSERT INTO user_book (StudentId, BookId, BorrowTime, ReturnTime, BorrowState, BookingState) "
                          "VALUES (?, ?, ?, NULL, 0, ?)",
                          (sid, bid, date.today().isoformat(), queue_no))
                update_in(conn,
                          "UPDATE book SET NumBookinged = NumBookinged + 1, UpdateTime = CURRENT_TIMESTAMP "
                          "WHERE BookId = ?", (bid,))
        except BusinessRuleError as exc:
            return False, str(exc)
        except sqlite3.Error as exc:
            log_error("reserve_book", str(exc))
            return False, "Reservation failed due to a database error. Please try again later."
        log_operation("reserve_book", sid, f"reserved book {bid} queue {queue_no}")
        return True, f"Reservation successful! '{title}' - your queue number is {queue_no}."

    def get_user_circulation(self, student_id):
        """Return {'borrowed': [...], 'reserved': [...], 'history': [...]} for a user."""
        sid = str(student_id or "").strip()
        rows = db_manager.execute_query(
            "SELECT u.RecordId, u.BookId, b.BookName, u.BorrowTime, u.ReturnTime, u.BorrowState, u.BookingState "
            "FROM user_book u LEFT JOIN book b ON b.BookId = u.BookId "
            "WHERE u.StudentId = ? ORDER BY u.BorrowTime DESC, u.RecordId DESC",
            (sid,))
        today = date.today()
        result = {"borrowed": [], "reserved": [], "history": []}
        for row in rows:
            if row["BorrowState"] == 1:
                due = self._due_date(row["BorrowTime"])
                row["DueDate"] = due.isoformat() if due else "-"
                row["Overdue"] = "Yes" if due and today > due else "No"
                result["borrowed"].append(row)
            elif row["BookingState"] > 0:
                result["reserved"].append(row)
            else:
                result["history"].append(row)
        return result

    def get_book_circulation(self, book_id):
        """Return {'book', 'loans', 'reservations'} for a book, or None if it does not exist."""
        bid = str(book_id or "").strip()
        books = db_manager.execute_query("SELECT * FROM book WHERE BookId = ?", (bid,))
        if not books:
            return None
        rows = db_manager.execute_query(
            "SELECT RecordId, StudentId, BorrowTime, ReturnTime, BorrowState, BookingState FROM user_book "
            "WHERE BookId = ? AND (BorrowState = 1 OR BookingState > 0) ORDER BY BorrowTime, RecordId",
            (bid,))
        loans = [row for row in rows if row["BorrowState"] == 1]
        reservations = sorted((row for row in rows if row["BorrowState"] == 0 and row["BookingState"] > 0),
                              key=lambda r: r["BookingState"])
        return {"book": books[0], "loans": loans, "reservations": reservations}


borrow_service = BorrowService()
