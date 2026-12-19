"""Circulation services: borrowing, returning, and reserving books."""
import sqlite3
from datetime import date, timedelta

from config.settings import LOAN_PERIOD_DAYS, LOW_STOCK_THRESHOLD, MAX_BORROW_ADMIN, MAX_BORROW_USER
from services.auth_service import auth_service, get_actor_id
from utils.database import db_manager
from utils.logger import log_error, log_operation, log_system_event
from utils.validators import validator

DB_ERROR = "A database error occurred. Please try again later."


class BorrowService:
    # ----- helpers -------------------------------------------------------
    def _check_ids(self, student_id, book_id):
        ok, error = validator.validate_student_id(student_id)
        if not ok:
            return False, f"Identity verification failed: {error}"
        ok, error = validator.validate_book_id(book_id)
        if not ok:
            return False, error
        return True, ""

    def _check_session_identity(self, student_id):
        """The borrower must be logged in. A regular user may only act under their own ID;
        administrators may act on behalf of any registered student."""
        current = auth_service.current_user
        if current is None:
            return False, "Identity verification failed: please log in before borrowing or reserving."
        if not current.is_administrator and current.student_id != student_id:
            return False, ("Identity verification failed: you can only borrow or reserve books "
                           "under your own student ID.")
        return True, ""

    def _insufficient_stock_message(self, book_name, stock):
        return (f"Insufficient stock: '{book_name}' has only {stock} copy(ies) in stock. "
                f"Books with fewer than {LOW_STOCK_THRESHOLD} copies cannot be borrowed. "
                "You can reserve it instead when no copies are available.")

    def _enrich_loan(self, row):
        item = dict(row)
        try:
            due = date.fromisoformat(str(row["BorrowTime"])) + timedelta(days=LOAN_PERIOD_DAYS)
            item["due_date"] = due.isoformat()
            item["overdue"] = date.today() > due
        except ValueError:
            item["due_date"] = None
            item["overdue"] = False
        return item

    # ----- borrow --------------------------------------------------------
    def borrow_book(self, student_id, book_id):
        student_id = (student_id or "").strip()
        book_id = (book_id or "").strip()
        ok, error = self._check_ids(student_id, book_id)
        if not ok:
            return False, error
        try:
            # Inventory check first: insufficient stock is reported before identity checks.
            book_rows = db_manager.execute_query(
                "SELECT BookName, NumStorage, NumCanBorrow FROM book WHERE BookId = ?", (book_id,))
            if book_rows:
                row = book_rows[0]
                if row["NumStorage"] < LOW_STOCK_THRESHOLD or row["NumCanBorrow"] <= 0:
                    return False, self._insufficient_stock_message(row["BookName"], row["NumStorage"])
            ok, error = self._check_session_identity(student_id)
            if not ok:
                return False, error
            with db_manager.transaction() as conn:
                ok, message = self._borrow_in_tx(conn, student_id, book_id)
        except sqlite3.Error as exc:
            log_error("borrow_book", str(exc))
            return False, DB_ERROR
        if ok:
            log_operation("borrow_book", get_actor_id(), f"student={student_id} book={book_id}")
        return ok, message

    def _borrow_in_tx(self, conn, student_id, book_id):
        user = conn.execute("SELECT StudentId, IsAdmin FROM user WHERE StudentId = ?",
                            (student_id,)).fetchone()
        if user is None:
            return False, "Identity verification failed: this student ID is not registered."
        book = conn.execute("SELECT * FROM book WHERE BookId = ?", (book_id,)).fetchone()
        if book is None:
            return False, f"Book {book_id} does not exist."
        title = book["BookName"]

        record = conn.execute("SELECT * FROM user_book WHERE StudentId = ? AND BookId = ?",
                              (student_id, book_id)).fetchone()
        if record is not None and record["BorrowState"] == 1:
            return False, f"Duplicate borrow: you already have '{title}' on loan."

        limit = MAX_BORROW_ADMIN if user["IsAdmin"] == 1 else MAX_BORROW_USER
        active = conn.execute(
            "SELECT COUNT(*) AS c FROM user_book WHERE StudentId = ? AND BorrowState = 1",
            (student_id,),
        ).fetchone()["c"]
        if active >= limit:
            return False, (f"Borrowing limit reached: at most {limit} books can be borrowed at a time. "
                           "Please return a book first.")

        holds_place = record is not None and (record["BookingState"] or 0) > 0
        available = book["NumCanBorrow"]
        if book["NumStorage"] < LOW_STOCK_THRESHOLD or available <= 0:
            return False, self._insufficient_stock_message(title, book["NumStorage"])
        if not holds_place and available <= book["NumBookinged"]:
            return False, ("Insufficient stock: all remaining copies of this book are reserved for "
                           "users in the queue. You can reserve it instead.")

        today = date.today()
        if holds_place:
            position = record["BookingState"]
            conn.execute("UPDATE book SET NumBookinged = NumBookinged - 1 WHERE BookId = ?", (book_id,))
            conn.execute("UPDATE user_book SET BookingState = BookingState - 1 "
                         "WHERE BookId = ? AND BookingState > ?", (book_id, position))

        conn.execute("UPDATE book SET NumStorage = NumStorage - 1, NumCanBorrow = NumCanBorrow - 1, "
                     "UpdateTime = CURRENT_TIMESTAMP WHERE BookId = ?", (book_id,))
        if record is None:
            conn.execute(
                "INSERT INTO user_book (StudentId, BookId, BorrowTime, ReturnTime, BorrowState, BookingState) "
                "VALUES (?, ?, ?, NULL, 1, 0)",
                (student_id, book_id, today.isoformat()),
            )
        else:
            conn.execute(
                "UPDATE user_book SET BorrowTime = ?, ReturnTime = NULL, BorrowState = 1, "
                "BookingState = 0, UpdateTime = CURRENT_TIMESTAMP WHERE StudentId = ? AND BookId = ?",
                (today.isoformat(), student_id, book_id),
            )
        due = today + timedelta(days=LOAN_PERIOD_DAYS)
        note = " Your reservation has been fulfilled." if holds_place else ""
        return True, (f"Borrowed '{title}' successfully.{note} Borrow date: {today.isoformat()}. "
                      f"Due date: {due.isoformat()}. Stock left: {book['NumStorage'] - 1}.")

    # ----- return --------------------------------------------------------
    def return_book(self, student_id, book_id):
        student_id = (student_id or "").strip()
        book_id = (book_id or "").strip()
        ok, error = self._check_ids(student_id, book_id)
        if not ok:
            return False, error
        try:
            with db_manager.transaction() as conn:
                ok, message = self._return_in_tx(conn, student_id, book_id)
        except sqlite3.Error as exc:
            log_error("return_book", str(exc))
            return False, DB_ERROR
        if ok:
            log_operation("return_book", get_actor_id(), f"student={student_id} book={book_id}")
        return ok, message

    def _return_in_tx(self, conn, student_id, book_id):
        record = conn.execute("SELECT * FROM user_book WHERE StudentId = ? AND BookId = ?",
                              (student_id, book_id)).fetchone()
        if record is None or record["BorrowState"] != 1:
            return False, "No active loan of this book was found under the given student ID."
        book = conn.execute("SELECT BookName FROM book WHERE BookId = ?", (book_id,)).fetchone()
        if book is None:
            return False, f"Book {book_id} does not exist."
        today = date.today().isoformat()
        conn.execute(
            "UPDATE user_book SET BorrowState = 0, ReturnTime = ?, UpdateTime = CURRENT_TIMESTAMP "
            "WHERE StudentId = ? AND BookId = ?",
            (today, student_id, book_id),
        )
        conn.execute("UPDATE book SET NumStorage = NumStorage + 1, NumCanBorrow = NumCanBorrow + 1, "
                     "UpdateTime = CURRENT_TIMESTAMP WHERE BookId = ?", (book_id,))
        message = f"Returned '{book['BookName']}' successfully. Return date: {today}."
        head = conn.execute(
            "SELECT StudentId FROM user_book WHERE BookId = ? AND BookingState = 1 AND BorrowState = 0",
            (book_id,),
        ).fetchone()
        if head is not None:
            message += (f" Student {head['StudentId']} is first in the reservation queue "
                        "and has been notified.")
            log_system_event("reservation_notice",
                             f"book={book_id} notified_student={head['StudentId']}")
        return True, message

    # ----- reserve -------------------------------------------------------
    def reserve_book(self, student_id, book_id):
        student_id = (student_id or "").strip()
        book_id = (book_id or "").strip()
        ok, error = self._check_session_identity(student_id)
        if not ok:
            return False, error
        ok, error = self._check_ids(student_id, book_id)
        if not ok:
            return False, error
        try:
            with db_manager.transaction() as conn:
                ok, message = self._reserve_in_tx(conn, student_id, book_id)
        except sqlite3.Error as exc:
            log_error("reserve_book", str(exc))
            return False, DB_ERROR
        if ok:
            log_operation("reserve_book", get_actor_id(), f"student={student_id} book={book_id}")
        return ok, message

    def _reserve_in_tx(self, conn, student_id, book_id):
        user = conn.execute("SELECT StudentId FROM user WHERE StudentId = ?", (student_id,)).fetchone()
        if user is None:
            return False, "Identity verification failed: this student ID is not registered."
        book = conn.execute("SELECT * FROM book WHERE BookId = ?", (book_id,)).fetchone()
        if book is None:
            return False, f"Book {book_id} does not exist."
        record = conn.execute("SELECT * FROM user_book WHERE StudentId = ? AND BookId = ?",
                              (student_id, book_id)).fetchone()
        if record is not None and record["BorrowState"] == 1:
            return False, "You already have this book on loan."
        if record is not None and (record["BookingState"] or 0) > 0:
            return False, f"You are already in the reservation queue (position {record['BookingState']})."
        if book["NumCanBorrow"] > 0:
            return False, "This book is currently available. Please borrow it directly instead of reserving."

        on_loan = conn.execute(
            "SELECT COUNT(*) AS c FROM user_book WHERE BookId = ? AND BorrowState = 1",
            (book_id,),
        ).fetchone()["c"]
        capacity = book["NumStorage"] + on_loan
        if book["NumBookinged"] >= capacity:
            return False, "The reservation queue for this book is full."

        position = book["NumBookinged"] + 1
        conn.execute("UPDATE book SET NumBookinged = NumBookinged + 1, "
                     "UpdateTime = CURRENT_TIMESTAMP WHERE BookId = ?", (book_id,))
        today = date.today().isoformat()
        if record is None:
            conn.execute(
                "INSERT INTO user_book (StudentId, BookId, BorrowTime, ReturnTime, BorrowState, BookingState) "
                "VALUES (?, ?, ?, NULL, 0, ?)",
                (student_id, book_id, today, position),
            )
        else:
            conn.execute(
                "UPDATE user_book SET BorrowTime = ?, ReturnTime = NULL, BorrowState = 0, "
                "BookingState = ?, UpdateTime = CURRENT_TIMESTAMP WHERE StudentId = ? AND BookId = ?",
                (today, position, student_id, book_id),
            )
        return True, (f"Reservation successful for '{book['BookName']}'. "
                      f"Your queue number is {position}.")

    # ----- queries -------------------------------------------------------
    def get_active_loans(self):
        rows = db_manager.execute_query(
            "SELECT ub.StudentId, u.Name, ub.BookId, b.BookName, ub.BorrowTime "
            "FROM user_book ub JOIN user u ON u.StudentId = ub.StudentId "
            "JOIN book b ON b.BookId = ub.BookId "
            "WHERE ub.BorrowState = 1 ORDER BY ub.BorrowTime, ub.StudentId"
        )
        return [self._enrich_loan(row) for row in rows]

    def get_overdue_loans(self):
        return [loan for loan in self.get_active_loans() if loan["overdue"]]

    def get_user_circulation(self, student_id):
        """Return the user's borrowed items, reservations, and past returns."""
        rows = db_manager.execute_query(
            "SELECT ub.StudentId, ub.BookId, ub.BorrowTime, ub.ReturnTime, ub.BorrowState, "
            "ub.BookingState, b.BookName, b.Auth FROM user_book ub "
            "JOIN book b ON b.BookId = ub.BookId WHERE ub.StudentId = ? "
            "ORDER BY ub.BorrowTime DESC",
            ((student_id or "").strip(),),
        )
        borrowed, reservations, history = [], [], []
        for row in rows:
            if row["BorrowState"] == 1:
                borrowed.append(self._enrich_loan(row))
            elif (row["BookingState"] or 0) > 0:
                reservations.append(dict(row))
            elif row["ReturnTime"]:
                history.append(dict(row))
        return {"borrowed": borrowed, "reservations": reservations, "history": history}


borrow_service = BorrowService()
