"""Circulation service: borrowing, returning, reserving and history queries."""

from datetime import date, datetime, timedelta

from config.settings import BUSINESS_RULES
from utils.database import (
    BusinessRuleError,
    db_manager,
    perform_transaction,
    tx_exec,
    tx_one,
    tx_scalar,
)
from utils.logger import get_current_operator, log_operation
from utils.validators import validator


def _text(value):
    return "" if value is None else str(value).strip()


def _parse_date(text):
    try:
        return datetime.strptime(str(text), "%Y-%m-%d").date()
    except (TypeError, ValueError):
        return None


class BorrowService:
    def __init__(self):
        self.loan_days = int(BUSINESS_RULES["loan_period_days"])
        self.max_copies = int(BUSINESS_RULES["max_copies_per_user_book"])

    @staticmethod
    def today_text():
        return date.today().isoformat()

    @staticmethod
    def borrow_limit_for(is_admin):
        key = "admin_borrow_limit" if is_admin else "regular_borrow_limit"
        return int(BUSINESS_RULES[key])

    def due_date_for(self, borrow_text):
        start = _parse_date(borrow_text)
        if start is None:
            return None
        return (start + timedelta(days=self.loan_days)).isoformat()

    def is_overdue(self, borrow_text):
        due = self.due_date_for(borrow_text)
        return due is not None and date.today().isoformat() > due

    @staticmethod
    def _check_ids(student_id, book_id):
        sid = _text(student_id)
        bid = _text(book_id)
        ok, message = validator.validate_student_id(sid)
        if not ok:
            return None, None, message
        ok, message = validator.validate_book_id(bid)
        if not ok:
            return None, None, message
        return sid, bid, ""

    @staticmethod
    def _remove_reservation(conn, sid, bid):
        """Delete a queued reservation and renumber the remaining queue. Returns True if removed."""
        row = tx_one(
            conn,
            "SELECT RecordId, BookingState FROM user_book WHERE StudentId = ? AND BookId = ? AND BookingState > 0",
            (sid, bid),
        )
        if row is None:
            return False
        tx_exec(conn, "DELETE FROM user_book WHERE RecordId = ?", (row["RecordId"],))
        tx_exec(
            conn,
            """UPDATE user_book SET BookingState = BookingState - 1, UpdateTime = CURRENT_TIMESTAMP
               WHERE BookId = ? AND BookingState > ?""",
            (bid, row["BookingState"]),
        )
        tx_exec(
            conn,
            "UPDATE book SET NumBookinged = MAX(NumBookinged - 1, 0), UpdateTime = CURRENT_TIMESTAMP WHERE BookId = ?",
            (bid,),
        )
        return True

    def borrow_book(self, student_id, book_id):
        sid, bid, error = self._check_ids(student_id, book_id)
        if error:
            return False, error
        today = self.today_text()

        def work(conn):
            user = tx_one(conn, "SELECT StudentId, IsAdmin FROM user WHERE StudentId = ?", (sid,))
            if user is None:
                raise BusinessRuleError("This student ID is not registered.")
            book = tx_one(conn, "SELECT BookId, BookName, NumCanBorrow FROM book WHERE BookId = ?", (bid,))
            if book is None:
                raise BusinessRuleError("Book not found. Please check the book ID.")
            if book["NumCanBorrow"] <= 0:
                raise BusinessRuleError(
                    f"'{book['BookName']}' is out of stock. You can reserve it to join the queue."
                )
            copies = tx_scalar(
                conn,
                "SELECT COUNT(*) FROM user_book WHERE StudentId = ? AND BookId = ? AND BorrowState = 1",
                (sid, bid),
            )
            if copies >= self.max_copies:
                raise BusinessRuleError(
                    f"This book has already been borrowed by you ({copies} copies). "
                    f"The maximum is {self.max_copies} copies per user."
                )
            limit = self.borrow_limit_for(int(user["IsAdmin"] or 0) == 1)
            total = tx_scalar(
                conn,
                "SELECT COUNT(*) FROM user_book WHERE StudentId = ? AND BorrowState = 1",
                (sid,),
            )
            if total >= limit:
                raise BusinessRuleError(f"Borrowing limit reached: you may hold at most {limit} books at a time.")
            pending = tx_one(
                conn,
                "SELECT RecordId FROM user_book WHERE StudentId = ? AND BookId = ? AND BookingState > 0",
                (sid, bid),
            )
            reserved_total = tx_scalar(
                conn,
                "SELECT COUNT(*) FROM user_book WHERE BookId = ? AND BookingState > 0",
                (bid,),
            )
            if pending is None and book["NumCanBorrow"] <= reserved_total:
                raise BusinessRuleError(
                    "All available copies are held for users waiting in the reservation queue."
                )
            if pending is not None:
                self._remove_reservation(conn, sid, bid)
            tx_exec(
                conn,
                """INSERT INTO user_book (StudentId, BookId, BorrowTime, ReturnTime, BorrowState, BookingState)
                   VALUES (?, ?, ?, NULL, 1, 0)""",
                (sid, bid, today),
            )
            tx_exec(
                conn,
                """UPDATE book SET NumCanBorrow = NumCanBorrow - 1, UpdateTime = CURRENT_TIMESTAMP
                   WHERE BookId = ? AND NumCanBorrow > 0""",
                (bid,),
            )
            return book["BookName"]

        ok, result = perform_transaction(work)
        if not ok:
            return False, result
        due = self.due_date_for(today)
        log_operation("borrow_book", sid, f"borrowed book {bid}, due {due}")
        return True, f"Borrow successful! '{result}' is due on {due}. Stock has been updated."

    def return_book(self, student_id, book_id):
        sid, bid, error = self._check_ids(student_id, book_id)
        if error:
            return False, error
        today = self.today_text()

        def work(conn):
            loan = tx_one(
                conn,
                """SELECT RecordId, BorrowTime FROM user_book
                   WHERE StudentId = ? AND BookId = ? AND BorrowState = 1
                   ORDER BY RecordId LIMIT 1""",
                (sid, bid),
            )
            if loan is None:
                raise BusinessRuleError("No active loan of this book was found for this student ID.")
            tx_exec(
                conn,
                """UPDATE user_book SET BorrowState = 0, ReturnTime = ?, UpdateTime = CURRENT_TIMESTAMP
                   WHERE RecordId = ?""",
                (today, loan["RecordId"]),
            )
            tx_exec(
                conn,
                """UPDATE book SET NumCanBorrow = NumCanBorrow + 1, UpdateTime = CURRENT_TIMESTAMP
                   WHERE BookId = ? AND NumCanBorrow < NumStorage""",
                (bid,),
            )
            head = tx_one(
                conn,
                """SELECT StudentId FROM user_book WHERE BookId = ? AND BookingState > 0
                   ORDER BY BookingState LIMIT 1""",
                (bid,),
            )
            return {
                "overdue": self.is_overdue(loan["BorrowTime"]),
                "next_student": head["StudentId"] if head else None,
            }

        ok, result = perform_transaction(work)
        if not ok:
            return False, result
        message = "Return successful. Stock has been updated."
        if result["overdue"]:
            message += " Note: this loan was returned after its due date."
        if result["next_student"]:
            message += f" The next reservation holder (student {result['next_student']}) has been notified."
            log_operation("reservation_notify", result["next_student"], f"book {bid} available for pickup")
        log_operation("return_book", sid, f"returned book {bid}")
        return True, message

    def reserve_book(self, student_id, book_id):
        sid, bid, error = self._check_ids(student_id, book_id)
        if error:
            return False, error
        today = self.today_text()

        def work(conn):
            user = tx_one(conn, "SELECT StudentId FROM user WHERE StudentId = ?", (sid,))
            if user is None:
                raise BusinessRuleError("This student ID is not registered.")
            book = tx_one(
                conn,
                "SELECT BookId, BookName, NumStorage, NumCanBorrow, NumBookinged FROM book WHERE BookId = ?",
                (bid,),
            )
            if book is None:
                raise BusinessRuleError("Book not found. Please check the book ID.")
            if book["NumCanBorrow"] > 0:
                raise BusinessRuleError("This book is currently available. Please borrow it instead of reserving.")
            if book["NumStorage"] <= 0:
                raise BusinessRuleError("This book has no copies in the library; reservation is not possible.")
            existing = tx_one(
                conn,
                "SELECT BookingState FROM user_book WHERE StudentId = ? AND BookId = ? AND BookingState > 0",
                (sid, bid),
            )
            if existing is not None:
                raise BusinessRuleError(
                    f"You are already in the reservation queue at position {existing['BookingState']}."
                )
            if book["NumBookinged"] >= book["NumStorage"]:
                raise BusinessRuleError("The reservation queue for this book is full.")
            position = tx_scalar(
                conn,
                "SELECT COALESCE(MAX(BookingState), 0) + 1 FROM user_book WHERE BookId = ?",
                (bid,),
            )
            tx_exec(
                conn,
                """INSERT INTO user_book (StudentId, BookId, BorrowTime, ReturnTime, BorrowState, BookingState)
                   VALUES (?, ?, ?, NULL, 0, ?)""",
                (sid, bid, today, position),
            )
            tx_exec(
                conn,
                "UPDATE book SET NumBookinged = NumBookinged + 1, UpdateTime = CURRENT_TIMESTAMP WHERE BookId = ?",
                (bid,),
            )
            return position

        ok, result = perform_transaction(work)
        if not ok:
            return False, result
        log_operation("reserve_book", sid, f"reserved book {bid} at queue position {result}")
        return True, f"Reservation successful! Your queue number is {result}."

    def cancel_reservation(self, student_id, book_id):
        sid, bid, error = self._check_ids(student_id, book_id)
        if error:
            return False, error

        def work(conn):
            if not self._remove_reservation(conn, sid, bid):
                raise BusinessRuleError("No reservation was found for this student and book.")
            return True

        ok, result = perform_transaction(work)
        if not ok:
            return False, result
        log_operation("cancel_reservation", get_current_operator(), f"cancelled reservation {sid}/{bid}")
        return True, "Reservation cancelled and the queue has been updated."

    def _decorate_loans(self, rows):
        for row in rows:
            row["DueDate"] = self.due_date_for(row["BorrowTime"]) or ""
            row["Overdue"] = "Yes" if self.is_overdue(row["BorrowTime"]) else "No"
        return rows

    def get_user_history(self, student_id):
        sid = _text(student_id)
        rows = db_manager.execute_query(
            """SELECT ub.RecordId, ub.BookId, b.BookName, ub.BorrowTime, ub.ReturnTime,
                      ub.BorrowState, ub.BookingState
               FROM user_book ub LEFT JOIN book b ON b.BookId = ub.BookId
               WHERE ub.StudentId = ?
               ORDER BY ub.BorrowTime DESC, ub.RecordId DESC""",
            (sid,),
        )
        borrowing, returned, reservations = [], [], []
        for row in rows:
            if row["BorrowState"] == 1:
                row["StudentId"] = sid
                row["DueDate"] = self.due_date_for(row["BorrowTime"]) or ""
                row["Overdue"] = "Yes" if self.is_overdue(row["BorrowTime"]) else "No"
                borrowing.append(row)
            elif row["BookingState"] and row["BookingState"] > 0:
                reservations.append(row)
            else:
                returned.append(row)
        return {"borrowing": borrowing, "returned": returned, "reservations": reservations}

    def get_all_active_loans(self):
        rows = db_manager.execute_query(
            """SELECT ub.StudentId AS StudentId, ub.BookId AS BookId, b.BookName AS BookName,
                      ub.BorrowTime AS BorrowTime
               FROM user_book ub LEFT JOIN book b ON b.BookId = ub.BookId
               WHERE ub.BorrowState = 1
               ORDER BY ub.BorrowTime, ub.RecordId"""
        )
        return self._decorate_loans(rows)

    def get_overdue_loans(self):
        return [row for row in self.get_all_active_loans() if row["Overdue"] == "Yes"]

    def get_reservation_queue(self, book_id):
        return db_manager.execute_query(
            """SELECT StudentId, BookingState, BorrowTime FROM user_book
               WHERE BookId = ? AND BookingState > 0 ORDER BY BookingState""",
            (_text(book_id),),
        )


borrow_service = BorrowService()
