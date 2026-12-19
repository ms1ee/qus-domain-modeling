"""Circulation service: borrowing, returning, reserving and history queries."""

from datetime import date, datetime, timedelta

from config.settings import (
    BORROW_LIMIT_ADMIN,
    BORROW_LIMIT_USER,
    LOAN_PERIOD_DAYS,
    MAX_COPIES_PER_USER,
    MAX_RESERVATIONS_PER_BOOK,
)
from services.auth_service import auth_service
from services.book_service import book_service
from services.user_service import user_service
from utils.database import DatabaseError, db_manager
from utils.logger import log_operation, log_system_event
from utils.validators import validator


def parse_date(value):
    try:
        return datetime.strptime(str(value), "%Y-%m-%d").date()
    except (TypeError, ValueError):
        return None


def _annotate_loan(item: dict) -> dict:
    borrow = parse_date(item.get("BorrowTime"))
    if borrow is None:
        item["DueDate"] = ""
        item["Overdue"] = False
    else:
        due = borrow + timedelta(days=LOAN_PERIOD_DAYS)
        item["DueDate"] = due.isoformat()
        item["Overdue"] = date.today() > due
    return item


class BorrowService:
    """Implements borrow, return and reservation business rules."""

    def borrow_limit_for(self, user) -> int:
        return BORROW_LIMIT_ADMIN if user.is_admin_user else BORROW_LIMIT_USER

    @staticmethod
    def _validate_ids(student_id, book_id):
        for valid, error in (validator.validate_student_id(student_id),
                             validator.validate_book_id(book_id)):
            if not valid:
                return False, error
        return True, ""

    def borrow_book(self, student_id, book_id):
        # Borrowing needs no login: the borrower is identified by the student ID entered.
        sid = "" if student_id is None else str(student_id).strip()
        bid = "" if book_id is None else str(book_id).strip()
        if not sid:
            return False, "Student ID cannot be empty."
        if not bid:
            return False, "Book ID cannot be empty."
        user = user_service.get_user_by_id(sid)
        if user is None:
            return False, "Student ID not found. Please register first."
        limit = self.borrow_limit_for(user)
        try:
            with db_manager.transaction() as tx:
                rows = tx.query("SELECT * FROM book WHERE BookId = ?", (bid,))
                if not rows:
                    return False, "Book ID not found."
                title = rows[0]["BookName"]

                # Duplicate check runs before the stock check so the message is accurate.
                same_book = tx.query(
                    "SELECT COUNT(*) AS c FROM user_book WHERE StudentId = ? AND BookId = ? "
                    "AND BorrowState = 1", (sid, bid))[0]["c"]
                if same_book >= MAX_COPIES_PER_USER:
                    return False, (f"'{title}' has already been borrowed by the current user "
                                   f"({same_book} copies). Each user may hold at most "
                                   f"{MAX_COPIES_PER_USER} copies of the same book.")

                active = tx.query(
                    "SELECT COUNT(*) AS c FROM user_book WHERE StudentId = ? AND BorrowState = 1",
                    (sid,))[0]["c"]
                if active >= limit:
                    return False, f"Borrowing limit reached: you may hold at most {limit} books."

                if rows[0]["NumStorage"] <= 0 or rows[0]["NumCanBorrow"] <= 0:
                    return False, (f"'{title}' is out of stock. "
                                   "You can reserve it to join the waiting queue.")

                # A reservation held by this student is fulfilled by borrowing.
                if tx.update("DELETE FROM user_book WHERE StudentId = ? AND BookId = ? "
                             "AND BookingState > 0", (sid, bid)):
                    tx.renumber_queue(bid)
                tx.update(
                    "INSERT INTO user_book (StudentId, BookId, BorrowTime, BorrowState, BookingState) "
                    "VALUES (?, ?, ?, 1, 0)",
                    (sid, bid, date.today().isoformat()),
                )
                tx.update(
                    "UPDATE book SET NumStorage = NumStorage - 1, NumCanBorrow = NumCanBorrow - 1, "
                    "UpdateTime = CURRENT_TIMESTAMP WHERE BookId = ?", (bid,))
                remaining = rows[0]["NumStorage"] - 1
        except DatabaseError:
            return False, "Borrowing failed because of a database error. Please try again."
        log_operation("borrow", sid, f"borrowed book {bid} ('{title}')")
        due = date.today() + timedelta(days=LOAN_PERIOD_DAYS)
        return True, (f"Borrowing successful! '{title}' (ID: {bid}) is due on {due.isoformat()}. "
                      f"Remaining stock: {remaining}.")

    def return_book(self, student_id, book_id):
        valid, error = self._validate_ids(student_id, book_id)
        if not valid:
            return False, error
        sid = student_id.strip()
        bid = book_id.strip()
        notified = None
        try:
            with db_manager.transaction() as tx:
                loans = tx.query(
                    "SELECT RecordId FROM user_book WHERE StudentId = ? AND BookId = ? "
                    "AND BorrowState = 1 ORDER BY RecordId LIMIT 1", (sid, bid))
                if not loans:
                    return False, f"No active loan of book {bid} was found for student {sid}."
                tx.update(
                    "UPDATE user_book SET ReturnTime = ?, BorrowState = 0, "
                    "UpdateTime = CURRENT_TIMESTAMP WHERE RecordId = ?",
                    (date.today().isoformat(), loans[0]["RecordId"]))
                tx.update(
                    "UPDATE book SET NumStorage = NumStorage + 1, NumCanBorrow = NumCanBorrow + 1, "
                    "UpdateTime = CURRENT_TIMESTAMP WHERE BookId = ?", (bid,))
                book = tx.query("SELECT BookName, NumStorage FROM book WHERE BookId = ?", (bid,))
                title = book[0]["BookName"] if book else bid
                stock = book[0]["NumStorage"] if book else 0
                head = tx.query(
                    "SELECT RecordId, StudentId FROM user_book WHERE BookId = ? AND BookingState > 0 "
                    "ORDER BY BookingState, RecordId LIMIT 1", (bid,))
                if head:
                    notified = head[0]["StudentId"]
                    tx.update("DELETE FROM user_book WHERE RecordId = ?", (head[0]["RecordId"],))
                    tx.renumber_queue(bid)
        except DatabaseError:
            return False, "Return failed because of a database error. Please try again."
        log_operation("return", sid, f"returned book {bid} ('{title}')")
        message = f"Return successful! '{title}' has been returned. Current stock: {stock}."
        if notified:
            log_system_event("reservation_notice",
                             f"book {bid} available; notified student {notified}")
            message += (f" Notice: student {notified} is next in the reservation queue "
                        "and has been notified that the book is available.")
        return True, message

    def reserve_book(self, student_id, book_id):
        valid, error = self._validate_ids(student_id, book_id)
        if not valid:
            return False, error
        sid = student_id.strip()
        bid = book_id.strip()
        if user_service.get_user_by_id(sid) is None:
            return False, "Student ID not found. Please register first."
        try:
            with db_manager.transaction() as tx:
                rows = tx.query("SELECT * FROM book WHERE BookId = ?", (bid,))
                if not rows:
                    return False, "Book ID not found."
                title = rows[0]["BookName"]
                if rows[0]["NumCanBorrow"] > 0 and rows[0]["NumStorage"] > 0:
                    return False, (f"'{title}' is currently available. "
                                   "Please borrow it directly instead of reserving.")
                existing = tx.query(
                    "SELECT BookingState FROM user_book WHERE StudentId = ? AND BookId = ? "
                    "AND BookingState > 0", (sid, bid))
                if existing:
                    return False, (f"You are already in the reservation queue "
                                   f"(queue number {existing[0]['BookingState']}).")
                waiting = tx.query(
                    "SELECT COUNT(*) AS c FROM user_book WHERE BookId = ? AND BookingState > 0",
                    (bid,))[0]["c"]
                if waiting >= MAX_RESERVATIONS_PER_BOOK:
                    return False, "The reservation queue for this book is full."
                tx.update(
                    "INSERT INTO user_book (StudentId, BookId, BorrowTime, BorrowState, BookingState) "
                    "VALUES (?, ?, ?, 0, ?)",
                    (sid, bid, date.today().isoformat(), waiting + 1))
                tx.renumber_queue(bid)
                position = tx.query(
                    "SELECT BookingState FROM user_book WHERE StudentId = ? AND BookId = ? "
                    "AND BookingState > 0", (sid, bid))[0]["BookingState"]
        except DatabaseError:
            return False, "Reservation failed because of a database error. Please try again."
        log_operation("reserve", sid, f"reserved book {bid} at queue {position}")
        return True, (f"Reservation successful for '{title}'. "
                      f"Your queue number is {position}.")

    def cancel_reservation(self, student_id, book_id):
        valid, error = self._validate_ids(student_id, book_id)
        if not valid:
            return False, error
        sid = student_id.strip()
        bid = book_id.strip()
        try:
            with db_manager.transaction() as tx:
                removed = tx.update(
                    "DELETE FROM user_book WHERE StudentId = ? AND BookId = ? AND BookingState > 0",
                    (sid, bid))
                if not removed:
                    return False, "No reservation was found for this book."
                tx.renumber_queue(bid)
        except DatabaseError:
            return False, "Cancellation failed because of a database error."
        log_operation("cancel_reservation", sid, f"cancelled reservation for book {bid}")
        return True, "Reservation cancelled."

    def get_user_history(self, student_id) -> dict:
        result = {"borrowing": [], "reserved": [], "returned": []}
        sid = str(student_id or "").strip()
        if not sid:
            return result
        try:
            rows = db_manager.execute_query(
                "SELECT ub.RecordId, ub.StudentId, ub.BookId, b.BookName, ub.BorrowTime, "
                "ub.ReturnTime, ub.BorrowState, ub.BookingState FROM user_book ub "
                "LEFT JOIN book b ON b.BookId = ub.BookId WHERE ub.StudentId = ? "
                "ORDER BY ub.BorrowTime DESC, ub.RecordId DESC", (sid,))
        except DatabaseError:
            return result
        for row in rows:
            item = dict(row)
            if row["BookingState"] and row["BookingState"] > 0:
                result["reserved"].append(item)
            elif row["BorrowState"] == 1:
                result["borrowing"].append(_annotate_loan(item))
            else:
                result["returned"].append(item)
        return result

    def get_book_status(self, book_id):
        book = book_service.get_book_by_id(book_id)
        if book is None:
            return None
        try:
            loans = db_manager.execute_query(
                "SELECT ub.StudentId, u.Name, ub.BorrowTime FROM user_book ub "
                "LEFT JOIN user u ON u.StudentId = ub.StudentId "
                "WHERE ub.BookId = ? AND ub.BorrowState = 1 ORDER BY ub.BorrowTime",
                (book.book_id,))
            queue = db_manager.execute_query(
                "SELECT ub.BookingState AS Position, ub.StudentId, u.Name FROM user_book ub "
                "LEFT JOIN user u ON u.StudentId = ub.StudentId "
                "WHERE ub.BookId = ? AND ub.BookingState > 0 ORDER BY ub.BookingState",
                (book.book_id,))
        except DatabaseError:
            loans, queue = [], []
        return {"book": book, "loans": [_annotate_loan(dict(r)) for r in loans], "queue": queue}

    def get_all_active_loans(self) -> list:
        try:
            rows = db_manager.execute_query(
                "SELECT ub.RecordId, ub.StudentId, u.Name, ub.BookId, b.BookName, ub.BorrowTime "
                "FROM user_book ub LEFT JOIN user u ON u.StudentId = ub.StudentId "
                "LEFT JOIN book b ON b.BookId = ub.BookId "
                "WHERE ub.BorrowState = 1 ORDER BY ub.BorrowTime, ub.RecordId")
        except DatabaseError:
            return []
        return [_annotate_loan(dict(r)) for r in rows]

    def get_overdue_loans(self) -> list:
        return [row for row in self.get_all_active_loans() if row["Overdue"]]

    def get_all_reservations(self) -> list:
        try:
            return db_manager.execute_query(
                "SELECT ub.BookId, b.BookName, ub.BookingState AS Position, ub.StudentId, u.Name "
                "FROM user_book ub LEFT JOIN book b ON b.BookId = ub.BookId "
                "LEFT JOIN user u ON u.StudentId = ub.StudentId "
                "WHERE ub.BookingState > 0 ORDER BY ub.BookId, ub.BookingState")
        except DatabaseError:
            return []

    def current_student_id(self):
        return auth_service.current_user.student_id if auth_service.current_user else None


borrow_service = BorrowService()
