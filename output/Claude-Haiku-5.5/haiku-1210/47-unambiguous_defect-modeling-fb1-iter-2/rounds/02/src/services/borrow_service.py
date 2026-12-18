"""Circulation operations: borrowing, returning, reserving and queue processing.

Inventory model used throughout:
  NumStorage   - copies currently on the shelf (decremented by borrow, incremented by return)
  NumCanBorrow - copies available for loan (kept equal to NumStorage)
  NumBookinged - length of the reservation queue
A reservation can only be placed while no copy is available; the queue may hold at most
as many entries as there are copies on loan.
"""
import threading
from datetime import date, timedelta
from typing import Optional

from config.settings import ADMIN_BORROW_LIMIT, LOAN_PERIOD_DAYS, USER_BORROW_LIMIT
from services.book_service import book_service
from services.user_service import user_service
from utils.database import DatabaseError, db_manager
from utils.logger import log_error, log_operation


class BorrowService:
    """Enforces circulation rules. Each state change runs inside a transaction."""

    def __init__(self) -> None:
        self._lock = threading.RLock()

    # ----- helpers ---------------------------------------------------------
    @staticmethod
    def _today() -> str:
        return date.today().isoformat()

    @staticmethod
    def due_date(borrow_time) -> Optional[str]:
        try:
            return (date.fromisoformat(str(borrow_time)) + timedelta(days=LOAN_PERIOD_DAYS)).isoformat()
        except (TypeError, ValueError):
            return None

    @staticmethod
    def is_overdue(borrow_time, return_time=None) -> bool:
        try:
            start = date.fromisoformat(str(borrow_time))
        except (TypeError, ValueError):
            return False
        end = date.today()
        if return_time:
            try:
                end = date.fromisoformat(str(return_time))
            except ValueError:
                pass
        return (end - start).days > LOAN_PERIOD_DAYS

    @staticmethod
    def _count(sql: str, params=()) -> int:
        rows = db_manager.execute_query(sql, params)
        return int(rows[0]["c"]) if rows else 0

    @staticmethod
    def _safe_query(sql: str, params=()) -> list:
        try:
            return db_manager.execute_query(sql, params)
        except DatabaseError as exc:
            log_error("CIRCULATION_QUERY", str(exc))
            return []

    @staticmethod
    def _loan_row(student_id: str, book_id: str):
        rows = db_manager.execute_query(
            "SELECT * FROM user_book WHERE StudentId = ? AND BookId = ?", (student_id, book_id)
        )
        return rows[0] if rows else None

    @staticmethod
    def _borrow_limit(user) -> int:
        return ADMIN_BORROW_LIMIT if user.is_administrator else USER_BORROW_LIMIT

    def count_active_loans(self, student_id: str) -> int:
        return self._count(
            "SELECT COUNT(*) AS c FROM user_book WHERE StudentId = ? AND BorrowState = 1", (student_id,)
        )

    # ----- borrow / return / reserve ----------------------------------------
    def borrow_book(self, student_id, book_id):
        try:
            with self._lock:
                user = user_service.get_user_by_id(student_id)
                if user is None:
                    return False, "User not found. Please check your student ID."
                book = book_service.get_book_by_id(book_id)
                if book is None:
                    return False, "Book not found. Please check the book ID."
                row = self._loan_row(user.student_id, book.book_id)
                if row is not None and int(row["BorrowState"] or 0) == 1:
                    return False, "Duplicate borrow: you have already borrowed this book and not returned it."
                if row is not None and int(row["BookingState"] or 0) > 0:
                    return False, (f"You are already in the reservation queue for this book "
                                   f"(queue number {row['BookingState']}). Wait for the notice.")
                if book.num_storage <= 0 or book.num_can_borrow <= 0:
                    return False, "Insufficient stock: this book is currently unavailable. You may reserve it."
                limit = self._borrow_limit(user)
                active = self.count_active_loans(user.student_id)
                if active >= limit:
                    return False, f"Borrowing limit reached ({limit} books). Please return a book first."
                today = self._today()
                statements = [
                    ("UPDATE book SET NumStorage = NumStorage - 1, NumCanBorrow = NumCanBorrow - 1, "
                     "UpdateTime = CURRENT_TIMESTAMP WHERE BookId = ?", (book.book_id,)),
                ]
                if row is not None:
                    statements.append((
                        "UPDATE user_book SET BorrowState = 1, BorrowTime = ?, ReturnTime = NULL, "
                        "BookingState = 0, UpdateTime = CURRENT_TIMESTAMP WHERE StudentId = ? AND BookId = ?",
                        (today, user.student_id, book.book_id),
                    ))
                else:
                    statements.append((
                        "INSERT INTO user_book (StudentId, BookId, BorrowTime, ReturnTime, BorrowState, BookingState) "
                        "VALUES (?, ?, ?, NULL, 1, 0)",
                        (user.student_id, book.book_id, today),
                    ))
                db_manager.execute_transaction(statements)
                log_operation("BORROW", user.student_id, f"book={book.book_id}")
                return True, (f"Borrowed '{book.book_name}' successfully. "
                              f"Borrow date: {today}, due date: {self.due_date(today)}.")
        except DatabaseError as exc:
            log_error("BORROW", str(exc))
            return False, "Borrowing failed due to a database error. Please try again."

    def return_book(self, student_id, book_id):
        try:
            with self._lock:
                row = self._loan_row(student_id, book_id)
                if row is None or int(row["BorrowState"] or 0) != 1:
                    return False, "No active loan for this book was found under your account."
                book = book_service.get_book_by_id(book_id)
                if book is None:
                    return False, "Book not found."
                today = self._today()
                overdue = self.is_overdue(row["BorrowTime"])
                db_manager.execute_transaction([
                    ("UPDATE user_book SET BorrowState = 0, ReturnTime = ?, UpdateTime = CURRENT_TIMESTAMP "
                     "WHERE StudentId = ? AND BookId = ?", (today, student_id, book_id)),
                    ("UPDATE book SET NumStorage = NumStorage + 1, NumCanBorrow = NumCanBorrow + 1, "
                     "UpdateTime = CURRENT_TIMESTAMP WHERE BookId = ?", (book_id,)),
                ])
                log_operation("RETURN", student_id, f"book={book_id}")
                messages = [f"Book '{book.book_name}' returned successfully. Return date: {today}."]
                if overdue:
                    messages.append("Note: this book was returned after the loan period (overdue).")
                messages.extend(self.process_reservation_queue(book_id))
                return True, "\n".join(messages)
        except DatabaseError as exc:
            log_error("RETURN", str(exc))
            return False, "Return failed due to a database error. Please try again."

    def process_reservation_queue(self, book_id) -> list:
        """Assign available copies to the head of the reservation queue, in order.

        Returns notification messages (also written to the system log)."""
        try:
            with self._lock:
                book = book_service.get_book_by_id(book_id)
                if book is None or book.num_storage <= 0:
                    return []
                queue = db_manager.execute_query(
                    "SELECT StudentId, BookingState FROM user_book WHERE BookId = ? AND BookingState > 0 "
                    "ORDER BY BookingState",
                    (book.book_id,),
                )
                if not queue:
                    return []
                count = min(len(queue), book.num_storage)
                today = self._today()
                due = self.due_date(today)
                statements, messages = [], []
                for entry in queue[:count]:
                    sid = entry["StudentId"]
                    statements.append((
                        "UPDATE user_book SET BorrowState = 1, BorrowTime = ?, ReturnTime = NULL, "
                        "BookingState = 0, UpdateTime = CURRENT_TIMESTAMP WHERE StudentId = ? AND BookId = ?",
                        (today, sid, book.book_id),
                    ))
                    user = user_service.get_user_by_id(sid)
                    who = f"{user.name} ({sid})" if user else sid
                    messages.append(f"Reservation notice: '{book.book_name}' is now available for {who}; "
                                    f"it has been borrowed for them (due {due}).")
                    log_operation("RESERVATION_FULFILLED", sid, f"book={book.book_id}")
                for position, entry in enumerate(queue[count:], start=1):
                    statements.append((
                        "UPDATE user_book SET BookingState = ?, UpdateTime = CURRENT_TIMESTAMP "
                        "WHERE StudentId = ? AND BookId = ?",
                        (position, entry["StudentId"], book.book_id),
                    ))
                statements.append((
                    "UPDATE book SET NumStorage = NumStorage - ?, NumCanBorrow = NumCanBorrow - ?, "
                    "NumBookinged = ?, UpdateTime = CURRENT_TIMESTAMP WHERE BookId = ?",
                    (count, count, len(queue) - count, book.book_id),
                ))
                db_manager.execute_transaction(statements)
                return messages
        except DatabaseError as exc:
            log_error("RESERVATION_QUEUE", str(exc))
            return []

    def reserve_book(self, student_id, book_id):
        try:
            with self._lock:
                user = user_service.get_user_by_id(student_id)
                if user is None:
                    return False, "User not found. Please check your student ID."
                book = book_service.get_book_by_id(book_id)
                if book is None:
                    return False, "Book not found. Please check the book ID."
                row = self._loan_row(user.student_id, book.book_id)
                if row is not None and int(row["BorrowState"] or 0) == 1:
                    return False, "You have already borrowed this book; no reservation is needed."
                if row is not None and int(row["BookingState"] or 0) > 0:
                    return False, f"You are already in the reservation queue (queue number {row['BookingState']})."
                if book.num_storage > 0 and book.num_can_borrow > 0:
                    return False, "This book is currently available. Please borrow it directly."
                on_loan = self._count(
                    "SELECT COUNT(*) AS c FROM user_book WHERE BookId = ? AND BorrowState = 1", (book.book_id,)
                )
                if book.num_bookinged >= on_loan:
                    return False, "The reservation queue for this book is full."
                queue_no = book.num_bookinged + 1
                if row is not None:
                    statement = ("UPDATE user_book SET BookingState = ?, UpdateTime = CURRENT_TIMESTAMP "
                                 "WHERE StudentId = ? AND BookId = ?",
                                 (queue_no, user.student_id, book.book_id))
                else:
                    statement = ("INSERT INTO user_book (StudentId, BookId, BorrowTime, ReturnTime, "
                                 "BorrowState, BookingState) VALUES (?, ?, ?, NULL, 0, ?)",
                                 (user.student_id, book.book_id, self._today(), queue_no))
                db_manager.execute_transaction([
                    statement,
                    ("UPDATE book SET NumBookinged = NumBookinged + 1, UpdateTime = CURRENT_TIMESTAMP "
                     "WHERE BookId = ?", (book.book_id,)),
                ])
                log_operation("RESERVE", user.student_id, f"book={book.book_id} queue={queue_no}")
                return True, (f"Reservation successful for '{book.book_name}'. "
                              f"Your queue number is {queue_no}.")
        except DatabaseError as exc:
            log_error("RESERVE", str(exc))
            return False, "Reservation failed due to a database error. Please try again."

    # ----- queries ---------------------------------------------------------
    def get_user_records(self, student_id) -> dict:
        rows = self._safe_query(
            "SELECT ub.BookId, b.BookName, ub.BorrowTime, ub.ReturnTime, ub.BorrowState, ub.BookingState "
            "FROM user_book ub JOIN book b ON b.BookId = ub.BookId "
            "WHERE ub.StudentId = ? ORDER BY ub.BorrowTime DESC, ub.BookId",
            (student_id,),
        )
        borrowed, reservations, history = [], [], []
        for row in rows:
            entry = dict(row)
            entry["DueDate"] = self.due_date(row["BorrowTime"])
            if int(row["BorrowState"] or 0) == 1:
                entry["Overdue"] = "Yes" if self.is_overdue(row["BorrowTime"]) else "No"
                borrowed.append(entry)
            elif int(row["BookingState"] or 0) > 0:
                reservations.append(entry)
            elif row["ReturnTime"]:
                history.append(entry)
        return {"borrowed": borrowed, "reservations": reservations, "history": history}

    def list_active_loans(self) -> list:
        rows = self._safe_query(
            "SELECT ub.StudentId, u.Name, ub.BookId, b.BookName, ub.BorrowTime "
            "FROM user_book ub JOIN user u ON u.StudentId = ub.StudentId "
            "JOIN book b ON b.BookId = ub.BookId "
            "WHERE ub.BorrowState = 1 ORDER BY ub.BorrowTime, ub.StudentId"
        )
        for row in rows:
            row["DueDate"] = self.due_date(row["BorrowTime"])
            row["Overdue"] = "Yes" if self.is_overdue(row["BorrowTime"]) else "No"
        return rows

    def list_overdue_loans(self) -> list:
        return [row for row in self.list_active_loans() if row["Overdue"] == "Yes"]

    def list_reservations(self) -> list:
        return self._safe_query(
            "SELECT ub.BookId, b.BookName, ub.BookingState, ub.StudentId, u.Name "
            "FROM user_book ub JOIN book b ON b.BookId = ub.BookId "
            "JOIN user u ON u.StudentId = ub.StudentId "
            "WHERE ub.BookingState > 0 ORDER BY ub.BookId, ub.BookingState"
        )

    def count_active_loans_total(self) -> int:
        try:
            return self._count("SELECT COUNT(*) AS c FROM user_book WHERE BorrowState = 1")
        except DatabaseError:
            return 0

    def count_active_reservations(self) -> int:
        try:
            return self._count("SELECT COUNT(*) AS c FROM user_book WHERE BookingState > 0")
        except DatabaseError:
            return 0


borrow_service = BorrowService()
