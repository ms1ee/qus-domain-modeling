"""Circulation service: borrowing, returning, reserving and cancelling reservations.

Each user/book pair has one row in user_book (primary key). A row is:
  - an active loan       when BorrowState = 1
  - a reservation        when BookingState > 0 (value = queue position)
  - a past loan          when BorrowState = 0, BookingState = 0 and ReturnTime is set
"""
import sqlite3
from datetime import date, timedelta

from config.settings import LOAN_PERIOD_DAYS, MAX_BORROW_ADMIN, MAX_BORROW_USER
from services.auth_service import auth_service
from services.book_service import apply_inventory_change
from utils.database import (DB_ERROR_MESSAGE, BusinessRuleError, DatabaseError, db_manager, fetch_all,
                            fetch_one)
from utils.logger import log_error, log_operation, log_system_event
from utils.validators import validator


def _borrow_limit(user_row):
    return MAX_BORROW_ADMIN if int(user_row.get("IsAdmin") or 0) == 1 else MAX_BORROW_USER


def _due_info(row):
    info = dict(row)
    try:
        due = date.fromisoformat(str(row["BorrowTime"])) + timedelta(days=LOAN_PERIOD_DAYS)
    except (ValueError, TypeError):
        info["due_date"] = "-"
        info["overdue"] = False
        return info
    info["due_date"] = due.isoformat()
    info["overdue"] = date.today() > due
    return info


class BorrowService:
    """Business rules for circulation."""

    @staticmethod
    def _prepare(student_id, book_id):
        """Common identity and input checks. Returns (student_id, book_id, error_message)."""
        if not auth_service.is_logged_in():
            return None, None, "Authentication required: please log in before using circulation functions."
        sid = "" if student_id is None else str(student_id).strip()
        bid = "" if book_id is None else str(book_id).strip()
        if sid != auth_service.current_user["StudentId"] and not auth_service.is_admin():
            return None, None, "Permission denied: you can only manage your own circulation records."
        ok, err = validator.validate_student_id(sid)
        if not ok:
            return None, None, err
        ok, err = validator.validate_book_id(bid)
        if not ok:
            return None, None, err
        return sid, bid, ""

    def _assign_next_reservation(self, conn, book_id):
        """Give the book to the first eligible user in the reservation queue. Returns the student ID or None."""
        queue = fetch_all(conn, "SELECT * FROM user_book WHERE BookId = ? AND BookingState > 0 "
                                "ORDER BY BookingState", (book_id,))
        for entry in queue:
            holder = fetch_one(conn, "SELECT StudentId, IsAdmin FROM user WHERE StudentId = ?",
                               (entry["StudentId"],))
            if holder is None:
                continue
            active = fetch_one(conn, "SELECT COUNT(*) AS cnt FROM user_book WHERE StudentId = ? "
                                     "AND BorrowState = 1", (holder["StudentId"],))["cnt"]
            if active >= _borrow_limit(holder):
                log_system_event("reservation skipped",
                                 f"{holder['StudentId']} reached the borrowing limit for {book_id}")
                continue
            conn.execute(
                "UPDATE user_book SET BorrowState = 1, BorrowTime = ?, ReturnTime = NULL, BookingState = 0, "
                "UpdateTime = CURRENT_TIMESTAMP WHERE StudentId = ? AND BookId = ?",
                (date.today().isoformat(), holder["StudentId"], book_id),
            )
            conn.execute("UPDATE user_book SET BookingState = BookingState - 1 "
                         "WHERE BookId = ? AND BookingState > ?", (book_id, entry["BookingState"]))
            apply_inventory_change(conn, book_id, available_delta=-1, reserved_delta=-1)
            log_system_event("reservation fulfilled",
                             f"book {book_id} assigned to {holder['StudentId']} from the queue")
            return holder["StudentId"]
        return None

    def borrow_book(self, student_id, book_id):
        sid, bid, error = self._prepare(student_id, book_id)
        if error:
            return False, error
        try:
            with db_manager.transaction() as conn:
                user = fetch_one(conn, "SELECT StudentId, IsAdmin FROM user WHERE StudentId = ?", (sid,))
                if user is None:
                    raise BusinessRuleError("User account not found.")
                book = fetch_one(conn, "SELECT * FROM book WHERE BookId = ?", (bid,))
                if book is None:
                    raise BusinessRuleError(f"Book '{bid}' does not exist.")
                record = fetch_one(conn, "SELECT * FROM user_book WHERE StudentId = ? AND BookId = ?",
                                   (sid, bid))
                if record and record["BorrowState"] == 1:
                    raise BusinessRuleError(
                        f"You have already borrowed '{book['BookName']}'. The same book cannot be borrowed twice.")
                holds_reservation = bool(record and record["BookingState"] > 0)
                limit = _borrow_limit(user)
                active = fetch_one(conn, "SELECT COUNT(*) AS cnt FROM user_book WHERE StudentId = ? "
                                         "AND BorrowState = 1", (sid,))["cnt"]
                if active >= limit:
                    raise BusinessRuleError(
                        f"Borrowing limit reached: you may hold at most {limit} books. Return a book first.")
                if book["NumCanBorrow"] <= 0:
                    raise BusinessRuleError(
                        f"Insufficient stock: no copies of '{book['BookName']}' are available. "
                        "You may reserve it instead.")
                if not holds_reservation and book["NumCanBorrow"] <= book["NumBookinged"]:
                    raise BusinessRuleError(
                        "All available copies are reserved for users in the queue. Please reserve the book instead.")
                now = date.today().isoformat()
                if record:
                    old_position = record["BookingState"]
                    conn.execute(
                        "UPDATE user_book SET BorrowTime = ?, ReturnTime = NULL, BorrowState = 1, BookingState = 0, "
                        "UpdateTime = CURRENT_TIMESTAMP WHERE StudentId = ? AND BookId = ?", (now, sid, bid))
                    if old_position > 0:
                        conn.execute("UPDATE user_book SET BookingState = BookingState - 1 "
                                     "WHERE BookId = ? AND BookingState > ?", (bid, old_position))
                else:
                    conn.execute(
                        "INSERT INTO user_book (StudentId, BookId, BorrowTime, ReturnTime, BorrowState, BookingState) "
                        "VALUES (?, ?, ?, NULL, 1, 0)", (sid, bid, now))
                apply_inventory_change(conn, bid, available_delta=-1,
                                       reserved_delta=-1 if holds_reservation else 0)
                title = book["BookName"]
        except BusinessRuleError as exc:
            return False, str(exc)
        except (sqlite3.Error, DatabaseError) as exc:
            log_error("borrow_book", str(exc))
            return False, DB_ERROR_MESSAGE
        log_operation("borrow_book", sid, f"borrowed {bid}")
        due = (date.today() + timedelta(days=LOAN_PERIOD_DAYS)).isoformat()
        return True, f"Borrow successful: '{title}' (ID {bid}). Due date: {due}."

    def return_book(self, student_id, book_id):
        sid, bid, error = self._prepare(student_id, book_id)
        if error:
            return False, error
        today = date.today()
        try:
            with db_manager.transaction() as conn:
                record = fetch_one(conn, "SELECT * FROM user_book WHERE StudentId = ? AND BookId = ? "
                                         "AND BorrowState = 1", (sid, bid))
                if record is None:
                    raise BusinessRuleError("No active loan of this book was found for this account.")
                book = fetch_one(conn, "SELECT BookName FROM book WHERE BookId = ?", (bid,))
                title = book["BookName"] if book else bid
                info = _due_info(record)
                overdue_days = (today - date.fromisoformat(info["due_date"])).days if info["overdue"] else 0
                conn.execute("UPDATE user_book SET BorrowState = 0, ReturnTime = ?, "
                             "UpdateTime = CURRENT_TIMESTAMP WHERE StudentId = ? AND BookId = ?",
                             (today.isoformat(), sid, bid))
                apply_inventory_change(conn, bid, available_delta=1)
                next_user = self._assign_next_reservation(conn, bid)
        except BusinessRuleError as exc:
            return False, str(exc)
        except (sqlite3.Error, DatabaseError, ValueError) as exc:
            log_error("return_book", str(exc))
            return False, DB_ERROR_MESSAGE
        message = f"Return successful: '{title}' (ID {bid})."
        if overdue_days > 0:
            message += f" Note: the book was returned {overdue_days} day(s) after the due date."
        if next_user:
            message += f" The book has been assigned to the next user in the reservation queue: {next_user}."
        log_operation("return_book", sid, f"returned {bid}")
        return True, message

    def reserve_book(self, student_id, book_id):
        sid, bid, error = self._prepare(student_id, book_id)
        if error:
            return False, error
        try:
            with db_manager.transaction() as conn:
                if fetch_one(conn, "SELECT StudentId FROM user WHERE StudentId = ?", (sid,)) is None:
                    raise BusinessRuleError("User account not found.")
                book = fetch_one(conn, "SELECT * FROM book WHERE BookId = ?", (bid,))
                if book is None:
                    raise BusinessRuleError(f"Book '{bid}' does not exist.")
                record = fetch_one(conn, "SELECT * FROM user_book WHERE StudentId = ? AND BookId = ?",
                                   (sid, bid))
                if record and record["BorrowState"] == 1:
                    raise BusinessRuleError("You are currently borrowing this book; no reservation is needed.")
                if record and record["BookingState"] > 0:
                    raise BusinessRuleError(
                        f"You are already in the reservation queue for this book at position {record['BookingState']}.")
                if book["NumCanBorrow"] - book["NumBookinged"] > 0:
                    raise BusinessRuleError("Copies of this book are available. Please borrow it directly.")
                if book["NumStorage"] <= 0:
                    raise BusinessRuleError("This book has no copies in the library and cannot be reserved.")
                if book["NumBookinged"] >= book["NumStorage"]:
                    raise BusinessRuleError("The reservation queue for this book is full.")
                position = book["NumBookinged"] + 1
                now = date.today().isoformat()
                if record:
                    conn.execute(
                        "UPDATE user_book SET BorrowTime = ?, ReturnTime = NULL, BorrowState = 0, BookingState = ?, "
                        "UpdateTime = CURRENT_TIMESTAMP WHERE StudentId = ? AND BookId = ?",
                        (now, position, sid, bid))
                else:
                    conn.execute(
                        "INSERT INTO user_book (StudentId, BookId, BorrowTime, ReturnTime, BorrowState, BookingState) "
                        "VALUES (?, ?, ?, NULL, 0, ?)", (sid, bid, now, position))
                apply_inventory_change(conn, bid, reserved_delta=1)
                title = book["BookName"]
        except BusinessRuleError as exc:
            return False, str(exc)
        except (sqlite3.Error, DatabaseError) as exc:
            log_error("reserve_book", str(exc))
            return False, DB_ERROR_MESSAGE
        log_operation("reserve_book", sid, f"reserved {bid} at queue position {position}")
        return True, f"Reservation successful for '{title}'. Your queue number is {position}."

    def cancel_reservation(self, student_id, book_id):
        sid, bid, error = self._prepare(student_id, book_id)
        if error:
            return False, error
        try:
            with db_manager.transaction() as conn:
                record = fetch_one(conn, "SELECT * FROM user_book WHERE StudentId = ? AND BookId = ? "
                                         "AND BookingState > 0", (sid, bid))
                if record is None:
                    raise BusinessRuleError("You do not have a reservation for this book.")
                position = record["BookingState"]
                conn.execute("DELETE FROM user_book WHERE StudentId = ? AND BookId = ?", (sid, bid))
                conn.execute("UPDATE user_book SET BookingState = BookingState - 1 "
                             "WHERE BookId = ? AND BookingState > ?", (bid, position))
                apply_inventory_change(conn, bid, reserved_delta=-1)
        except BusinessRuleError as exc:
            return False, str(exc)
        except (sqlite3.Error, DatabaseError) as exc:
            log_error("cancel_reservation", str(exc))
            return False, DB_ERROR_MESSAGE
        log_operation("cancel_reservation", sid, f"cancelled reservation for {bid}")
        return True, f"Reservation for book {bid} has been cancelled."

    def get_user_circulation(self, student_id):
        """Return the user's current loans, reservations and past returns."""
        sid = "" if student_id is None else str(student_id).strip()
        rows = db_manager.execute_query(
            "SELECT ub.StudentId, ub.BookId, ub.BorrowTime, ub.ReturnTime, ub.BorrowState, ub.BookingState, "
            "b.BookName, b.Auth FROM user_book ub JOIN book b ON b.BookId = ub.BookId "
            "WHERE ub.StudentId = ? ORDER BY ub.BorrowTime DESC, ub.BookId", (sid,))
        borrowed, reserved, history = [], [], []
        for row in rows:
            if row["BorrowState"] == 1:
                borrowed.append(_due_info(row))
            elif row["BookingState"] > 0:
                reserved.append(dict(row))
            elif row["ReturnTime"]:
                history.append(dict(row))
        return {"borrowed": borrowed, "reserved": reserved, "history": history}

    def get_all_active_loans(self):
        rows = db_manager.execute_query(
            "SELECT ub.StudentId, u.Name, ub.BookId, b.BookName, ub.BorrowTime FROM user_book ub "
            "JOIN user u ON u.StudentId = ub.StudentId JOIN book b ON b.BookId = ub.BookId "
            "WHERE ub.BorrowState = 1 ORDER BY ub.BorrowTime, ub.StudentId")
        return [_due_info(row) for row in rows]

    def get_reservation_queue(self, book_id):
        bid = "" if book_id is None else str(book_id).strip()
        return db_manager.execute_query(
            "SELECT ub.StudentId, u.Name, ub.BookingState FROM user_book ub "
            "JOIN user u ON u.StudentId = ub.StudentId "
            "WHERE ub.BookId = ? AND ub.BookingState > 0 ORDER BY ub.BookingState", (bid,))


borrow_service = BorrowService()
