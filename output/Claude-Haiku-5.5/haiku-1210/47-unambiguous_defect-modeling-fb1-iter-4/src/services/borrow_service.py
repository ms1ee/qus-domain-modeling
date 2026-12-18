"""Circulation management: borrowing, returning, reserving and personal records."""
import sqlite3
from datetime import date, timedelta

from config.settings import BORROW_LIMIT_ADMIN, BORROW_LIMIT_USER, LOAN_PERIOD_DAYS
from services.auth_service import auth_service
from services.inventory import renumber_reservation_queue
from utils.database import db_manager, fetch_one_in
from utils.logger import log_error, log_operation, log_system_event
from utils.validators import validator

DB_ERROR_MESSAGE = "A database error occurred. Please try again later."


def _clean(value):
    return "" if value is None else str(value).strip()


def _first_error(*results):
    for ok, err in results:
        if not ok:
            return err
    return None


class BorrowService:
    def get_borrow_limit(self, is_admin):
        return BORROW_LIMIT_ADMIN if is_admin else BORROW_LIMIT_USER

    def due_date(self, borrow_time):
        try:
            return (date.fromisoformat(str(borrow_time)) + timedelta(days=LOAN_PERIOD_DAYS)).isoformat()
        except ValueError:
            return "-"

    def is_overdue(self, borrow_time):
        try:
            due = date.fromisoformat(str(borrow_time)) + timedelta(days=LOAN_PERIOD_DAYS)
        except ValueError:
            return False
        return date.today() > due

    # ----- borrowing -----
    def borrow_book(self, student_id, book_id):
        sid, bid = _clean(student_id), _clean(book_id)
        err = _first_error(validator.validate_student_id(sid), validator.validate_book_id(bid))
        if err:
            return False, err
        try:
            with db_manager.transaction() as conn:
                ok, message = self._do_borrow(conn, sid, bid)
        except (sqlite3.Error, OSError) as exc:
            log_error("BORROW", f"{sid}/{bid}: {exc}")
            return False, DB_ERROR_MESSAGE
        log_operation("BORROW" if ok else "BORROW_REJECTED", sid, f"book={bid} | {message}")
        return ok, message

    def _do_borrow(self, conn, sid, bid):
        user = fetch_one_in(conn, "SELECT StudentId, Name, IsAdmin FROM user WHERE StudentId = ?", (sid,))
        if user is None:
            return False, "Identity check failed: this student ID is not registered."
        book = fetch_one_in(conn, "SELECT * FROM book WHERE BookId = ?", (bid,))
        if book is None:
            return False, f"Book ID '{bid}' does not exist."
        record = fetch_one_in(conn, "SELECT * FROM user_book WHERE StudentId = ? AND BookId = ?", (sid, bid))
        if record is not None and record["BorrowState"] == 1:
            return False, "Duplicate borrow: you already have this book on loan. Return it before borrowing again."
        loans = fetch_one_in(
            conn, "SELECT COUNT(*) AS c FROM user_book WHERE StudentId = ? AND BorrowState = 1", (sid,)
        )["c"]
        limit = self.get_borrow_limit(int(user["IsAdmin"] or 0) == 1)
        if loans >= limit:
            return False, f"Borrowing limit reached: you may hold at most {limit} book(s) at a time."
        own_reservation = record is not None and record["BookingState"] > 0
        reserved_for_others = book["NumBookinged"] - (1 if own_reservation else 0)
        stock = book["NumStorage"]
        if stock <= 0:
            return False, (f"Insufficient stock: '{book['BookName']}' has no copies available. "
                           "You can place a reservation instead.")
        if stock - reserved_for_others <= 0:
            return False, ("Available copies are held for users in the reservation queue. "
                           "Please reserve the book instead.")
        today = date.today().isoformat()
        if record is None:
            conn.execute(
                "INSERT INTO user_book (StudentId, BookId, BorrowTime, ReturnTime, BorrowState, BookingState) "
                "VALUES (?, ?, ?, NULL, 1, 0)",
                (sid, bid, today),
            )
        else:
            conn.execute(
                "UPDATE user_book SET BorrowTime = ?, ReturnTime = NULL, BorrowState = 1, BookingState = 0, "
                "UpdateTime = CURRENT_TIMESTAMP WHERE StudentId = ? AND BookId = ?",
                (today, sid, bid),
            )
        conn.execute(
            "UPDATE book SET NumStorage = NumStorage - 1, NumCanBorrow = NumCanBorrow - 1, "
            "UpdateTime = CURRENT_TIMESTAMP WHERE BookId = ?",
            (bid,),
        )
        if own_reservation:
            renumber_reservation_queue(conn, bid)
        due = self.due_date(today)
        return True, f"Borrow successful: '{book['BookName']}' (ID: {bid}). Due date: {due}."

    # ----- returning -----
    def return_book(self, student_id, book_id):
        sid, bid = _clean(student_id), _clean(book_id)
        err = _first_error(validator.validate_student_id(sid), validator.validate_book_id(bid))
        if err:
            return False, err
        try:
            with db_manager.transaction() as conn:
                ok, message = self._do_return(conn, sid, bid)
        except (sqlite3.Error, OSError) as exc:
            log_error("RETURN", f"{sid}/{bid}: {exc}")
            return False, DB_ERROR_MESSAGE
        log_operation("RETURN" if ok else "RETURN_REJECTED", sid, f"book={bid} | {message}")
        return ok, message

    def _do_return(self, conn, sid, bid):
        record = fetch_one_in(conn, "SELECT * FROM user_book WHERE StudentId = ? AND BookId = ?", (sid, bid))
        if record is None or record["BorrowState"] != 1:
            return False, "No active loan of this book was found under your student ID."
        book = fetch_one_in(conn, "SELECT BookName FROM book WHERE BookId = ?", (bid,))
        if book is None:
            return False, "Book not found."
        today = date.today().isoformat()
        conn.execute(
            "UPDATE user_book SET ReturnTime = ?, BorrowState = 0, UpdateTime = CURRENT_TIMESTAMP "
            "WHERE StudentId = ? AND BookId = ?",
            (today, sid, bid),
        )
        conn.execute(
            "UPDATE book SET NumStorage = NumStorage + 1, NumCanBorrow = NumCanBorrow + 1, "
            "UpdateTime = CURRENT_TIMESTAMP WHERE BookId = ?",
            (bid,),
        )
        message = f"Return successful: '{book['BookName']}' (ID: {bid}) returned on {today}."
        notice = self._assign_to_next_reserver(conn, bid)
        if notice:
            message += " " + notice
        return True, message

    def _assign_to_next_reserver(self, conn, bid):
        """Give the returned copy to the first user in the reservation queue (FIFO)."""
        head = fetch_one_in(
            conn,
            "SELECT StudentId, BookingState FROM user_book WHERE BookId = ? AND BookingState > 0 "
            "ORDER BY BookingState LIMIT 1",
            (bid,),
        )
        if head is None:
            return None
        head_sid = head["StudentId"]
        user = fetch_one_in(conn, "SELECT IsAdmin FROM user WHERE StudentId = ?", (head_sid,))
        loans = fetch_one_in(
            conn, "SELECT COUNT(*) AS c FROM user_book WHERE StudentId = ? AND BorrowState = 1", (head_sid,)
        )["c"]
        limit = self.get_borrow_limit(user is not None and int(user["IsAdmin"] or 0) == 1)
        if user is None or loans >= limit:
            log_system_event("RESERVATION_WAITING", f"book={bid} next={head_sid} at borrowing limit")
            return f"The next reserver ({head_sid}) has reached the borrowing limit; the copy stays available."
        today = date.today().isoformat()
        conn.execute(
            "UPDATE user_book SET BorrowTime = ?, ReturnTime = NULL, BorrowState = 1, BookingState = 0, "
            "UpdateTime = CURRENT_TIMESTAMP WHERE StudentId = ? AND BookId = ?",
            (today, head_sid, bid),
        )
        conn.execute(
            "UPDATE book SET NumStorage = NumStorage - 1, NumCanBorrow = NumCanBorrow - 1, "
            "UpdateTime = CURRENT_TIMESTAMP WHERE BookId = ?",
            (bid,),
        )
        renumber_reservation_queue(conn, bid)
        log_system_event("RESERVATION_FULFILLED", f"book={bid} student={head_sid} (notified)")
        return f"Queue position 1 was served: the copy was assigned to {head_sid}, who has been notified."

    # ----- reserving -----
    def reserve_book(self, student_id, book_id):
        sid, bid = _clean(student_id), _clean(book_id)
        err = _first_error(validator.validate_student_id(sid), validator.validate_book_id(bid))
        if err:
            return False, err
        try:
            with db_manager.transaction() as conn:
                ok, message = self._do_reserve(conn, sid, bid)
        except (sqlite3.Error, OSError) as exc:
            log_error("RESERVE", f"{sid}/{bid}: {exc}")
            return False, DB_ERROR_MESSAGE
        log_operation("RESERVE" if ok else "RESERVE_REJECTED", sid, f"book={bid} | {message}")
        return ok, message

    def _do_reserve(self, conn, sid, bid):
        user = fetch_one_in(conn, "SELECT StudentId FROM user WHERE StudentId = ?", (sid,))
        if user is None:
            return False, "Identity check failed: this student ID is not registered."
        book = fetch_one_in(conn, "SELECT * FROM book WHERE BookId = ?", (bid,))
        if book is None:
            return False, f"Book ID '{bid}' does not exist."
        record = fetch_one_in(conn, "SELECT * FROM user_book WHERE StudentId = ? AND BookId = ?", (sid, bid))
        if record is not None and record["BorrowState"] == 1:
            return False, "You are currently borrowing this book; a reservation is not needed."
        if record is not None and record["BookingState"] > 0:
            return False, f"You are already in the reservation queue (position {record['BookingState']})."
        if book["NumStorage"] > 0:
            return False, "This book is currently available. Please borrow it directly."
        on_loan = fetch_one_in(
            conn, "SELECT COUNT(*) AS c FROM user_book WHERE BookId = ? AND BorrowState = 1", (bid,)
        )["c"]
        total_copies = book["NumStorage"] + on_loan
        if book["NumBookinged"] >= total_copies:
            return False, "The reservation queue for this book is full."
        position = fetch_one_in(
            conn, "SELECT COALESCE(MAX(BookingState), 0) + 1 AS p FROM user_book WHERE BookId = ?", (bid,)
        )["p"]
        today = date.today().isoformat()
        if record is None:
            conn.execute(
                "INSERT INTO user_book (StudentId, BookId, BorrowTime, ReturnTime, BorrowState, BookingState) "
                "VALUES (?, ?, ?, NULL, 0, ?)",
                (sid, bid, today, position),
            )
        else:
            conn.execute(
                "UPDATE user_book SET BorrowTime = ?, ReturnTime = NULL, BorrowState = 0, BookingState = ?, "
                "UpdateTime = CURRENT_TIMESTAMP WHERE StudentId = ? AND BookId = ?",
                (today, position, sid, bid),
            )
        conn.execute(
            "UPDATE book SET NumBookinged = NumBookinged + 1, UpdateTime = CURRENT_TIMESTAMP WHERE BookId = ?",
            (bid,),
        )
        return True, (f"Reservation successful for '{book['BookName']}' (ID: {bid}). "
                      f"Your queue number is {position}.")

    # ----- queries -----
    def get_user_records(self, student_id):
        sid = _clean(student_id)
        rows = db_manager.execute_query(
            "SELECT ub.StudentId, ub.BookId, ub.BorrowTime, ub.ReturnTime, ub.BorrowState, ub.BookingState, "
            "b.BookName, b.Auth FROM user_book ub JOIN book b ON b.BookId = ub.BookId "
            "WHERE ub.StudentId = ? ORDER BY ub.BorrowTime DESC, ub.BookId",
            (sid,),
        )
        result = {"borrowed": [], "reserved": [], "returned": []}
        for row in rows:
            if row["BorrowState"] == 1:
                row["DueDate"] = self.due_date(row["BorrowTime"])
                row["Overdue"] = "YES" if self.is_overdue(row["BorrowTime"]) else "no"
                result["borrowed"].append(row)
            elif row["BookingState"] and row["BookingState"] > 0:
                result["reserved"].append(row)
            elif row["ReturnTime"]:
                result["returned"].append(row)
        return result

    def get_all_active_loans(self):
        rows = db_manager.execute_query(
            "SELECT ub.StudentId, u.Name, ub.BookId, b.BookName, ub.BorrowTime "
            "FROM user_book ub JOIN user u ON u.StudentId = ub.StudentId "
            "JOIN book b ON b.BookId = ub.BookId WHERE ub.BorrowState = 1 ORDER BY ub.BorrowTime",
        )
        for row in rows:
            row["DueDate"] = self.due_date(row["BorrowTime"])
            row["Overdue"] = "YES" if self.is_overdue(row["BorrowTime"]) else "no"
        return rows

    def get_overdue_loans(self):
        return [row for row in self.get_all_active_loans() if row["Overdue"] == "YES"]


borrow_service = BorrowService()
