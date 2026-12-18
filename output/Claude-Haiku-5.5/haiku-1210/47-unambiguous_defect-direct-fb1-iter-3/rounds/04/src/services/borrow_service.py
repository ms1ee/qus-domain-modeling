"""Circulation service: borrowing, returning and reserving books."""
import sqlite3
from datetime import date, timedelta

from config.settings import LOAN_PERIOD_DAYS, MAX_BORROW_ADMIN, MAX_BORROW_REGULAR
from utils.database import db_manager, fetch_all
from utils.logger import log_error, log_operation
from utils.validators import validator

DB_ERROR_MESSAGE = "A database error occurred. Please try again."


def _parse_date(text):
    try:
        return date.fromisoformat(str(text)[:10])
    except (TypeError, ValueError):
        return None


class BorrowService:
    @staticmethod
    def _norm(value):
        return "" if value is None else str(value).strip()

    @staticmethod
    def get_borrow_limit(is_admin):
        return MAX_BORROW_ADMIN if is_admin else MAX_BORROW_REGULAR

    @staticmethod
    def _fetch_user(conn, sid):
        rows = fetch_all(conn, "SELECT StudentId, Name, IsAdmin FROM user WHERE StudentId = ?", (sid,))
        return rows[0] if rows else None

    @staticmethod
    def _fetch_book(conn, bid):
        rows = fetch_all(conn, "SELECT * FROM book WHERE BookId = ?", (bid,))
        return rows[0] if rows else None

    @staticmethod
    def _fetch_record(conn, sid, bid):
        rows = fetch_all(conn, "SELECT * FROM user_book WHERE StudentId = ? AND BookId = ?", (sid, bid))
        return rows[0] if rows else None

    @staticmethod
    def _count_active(conn, sid):
        return fetch_all(conn, "SELECT COUNT(*) AS c FROM user_book WHERE StudentId = ? AND BorrowState = 1",
                         (sid,))[0]["c"]

    @staticmethod
    def _count_active_for_book(conn, bid):
        return fetch_all(conn, "SELECT COUNT(*) AS c FROM user_book WHERE BookId = ? AND BorrowState = 1",
                         (bid,))[0]["c"]

    @staticmethod
    def _release_reservation_slot(conn, bid, position):
        """Remove one queue position: shift later reservations up and decrement the count."""
        conn.execute("UPDATE user_book SET BookingState = BookingState - 1, "
                     "UpdateTime = CURRENT_TIMESTAMP WHERE BookId = ? AND BookingState > ?",
                     (bid, position))
        conn.execute("UPDATE book SET NumBookinged = CASE WHEN NumBookinged > 0 "
                     "THEN NumBookinged - 1 ELSE 0 END WHERE BookId = ?", (bid,))

    # ----- borrow ----------------------------------------------------------
    def borrow_book(self, student_id, book_id):
        sid = self._norm(student_id)
        bid = self._norm(book_id)
        ok, err = validator.validate_student_id(sid)
        if not ok:
            return False, f"Identity verification failed: {err}"
        ok, err = validator.validate_book_id(bid)
        if not ok:
            return False, f"Invalid book ID: {err}"
        try:
            with db_manager.transaction() as conn:
                user = self._fetch_user(conn, sid)
                if user is None:
                    return False, "Identity verification failed: student ID is not registered."
                book = self._fetch_book(conn, bid)
                if book is None:
                    return False, f"Book '{bid}' was not found."
                record = self._fetch_record(conn, sid, bid)
                if record and record["BorrowState"] == 1:
                    return False, "You have already borrowed this book. Return it before borrowing again."
                limit = self.get_borrow_limit(bool(user["IsAdmin"]))
                active = self._count_active(conn, sid)
                if active >= limit:
                    return False, f"Borrowing limit reached ({active}/{limit}). Return a book first."
                if book["NumCanBorrow"] <= 0:
                    return False, (f"Insufficient stock for '{book['BookName']}'. "
                                   "You may reserve it instead.")
                if record and record["BookingState"] and record["BookingState"] > 0:
                    self._release_reservation_slot(conn, bid, record["BookingState"])
                today = date.today().isoformat()
                if record:
                    conn.execute(
                        "UPDATE user_book SET BorrowTime = ?, ReturnTime = NULL, BorrowState = 1, "
                        "BookingState = 0, UpdateTime = CURRENT_TIMESTAMP "
                        "WHERE StudentId = ? AND BookId = ?", (today, sid, bid))
                else:
                    conn.execute(
                        "INSERT INTO user_book (StudentId, BookId, BorrowTime, ReturnTime, "
                        "BorrowState, BookingState) VALUES (?, ?, ?, NULL, 1, 0)",
                        (sid, bid, today))
                conn.execute("UPDATE book SET NumStorage = NumStorage - 1, "
                             "NumCanBorrow = NumCanBorrow - 1, "
                             "UpdateTime = CURRENT_TIMESTAMP WHERE BookId = ?", (bid,))
                title = book["BookName"]
        except sqlite3.Error as exc:
            log_error("borrow", str(exc))
            return False, DB_ERROR_MESSAGE
        due = date.today() + timedelta(days=LOAN_PERIOD_DAYS)
        log_operation("borrow", sid, f"book={bid}")
        return True, (f"Borrow successful! '{title}' is due on {due.isoformat()} "
                      f"({LOAN_PERIOD_DAYS} days loan period).")

    # ----- return ----------------------------------------------------------
    def return_book(self, student_id, book_id):
        sid = self._norm(student_id)
        bid = self._norm(book_id)
        ok, err = validator.validate_student_id(sid)
        if not ok:
            return False, f"Identity verification failed: {err}"
        ok, err = validator.validate_book_id(bid)
        if not ok:
            return False, f"Invalid book ID: {err}"
        notified = None
        try:
            with db_manager.transaction() as conn:
                record = self._fetch_record(conn, sid, bid)
                if not record or record["BorrowState"] != 1:
                    return False, "No active loan was found for this student and book."
                book = self._fetch_book(conn, bid)
                if book is None:
                    return False, f"Book '{bid}' was not found."
                today = date.today()
                borrow_date = _parse_date(record["BorrowTime"]) or today
                days_out = (today - borrow_date).days
                conn.execute(
                    "UPDATE user_book SET BorrowState = 0, ReturnTime = ?, "
                    "UpdateTime = CURRENT_TIMESTAMP WHERE StudentId = ? AND BookId = ?",
                    (today.isoformat(), sid, bid))
                conn.execute("UPDATE book SET NumStorage = NumStorage + 1, "
                             "NumCanBorrow = NumCanBorrow + 1, "
                             "UpdateTime = CURRENT_TIMESTAMP WHERE BookId = ?", (bid,))
                next_rows = fetch_all(
                    conn, "SELECT StudentId, BookingState FROM user_book WHERE BookId = ? "
                          "AND BookingState > 0 ORDER BY BookingState LIMIT 1", (bid,))
                if next_rows:
                    notified = next_rows[0]["StudentId"]
                title = book["BookName"]
        except sqlite3.Error as exc:
            log_error("return", str(exc))
            return False, DB_ERROR_MESSAGE
        log_operation("return", sid, f"book={bid}")
        message = f"Return successful! '{title}' was returned on {date.today().isoformat()}."
        if days_out > LOAN_PERIOD_DAYS:
            message += f" Note: the book was returned {days_out - LOAN_PERIOD_DAYS} day(s) overdue."
        if notified:
            log_operation("reservation notice", notified, f"book={bid} available")
            message += f" Reservation queue: student {notified} has been notified."
        return True, message

    # ----- reservation -----------------------------------------------------
    def reserve_book(self, student_id, book_id):
        sid = self._norm(student_id)
        bid = self._norm(book_id)
        ok, err = validator.validate_student_id(sid)
        if not ok:
            return False, f"Identity verification failed: {err}"
        ok, err = validator.validate_book_id(bid)
        if not ok:
            return False, f"Invalid book ID: {err}"
        try:
            with db_manager.transaction() as conn:
                if self._fetch_user(conn, sid) is None:
                    return False, "Identity verification failed: student ID is not registered."
                book = self._fetch_book(conn, bid)
                if book is None:
                    return False, f"Book '{bid}' was not found."
                record = self._fetch_record(conn, sid, bid)
                if record and record["BorrowState"] == 1:
                    return False, "You currently borrow this book; it cannot be reserved."
                if record and record["BookingState"] and record["BookingState"] > 0:
                    return False, (f"You are already in the reservation queue at position "
                                   f"{record['BookingState']} for this book.")
                if book["NumCanBorrow"] > 0:
                    return False, f"'{book['BookName']}' is currently available. Please borrow it directly."
                total_copies = book["NumStorage"] + self._count_active_for_book(conn, bid)
                if book["NumBookinged"] >= total_copies:
                    return False, "The reservation queue for this book is full."
                max_q = fetch_all(conn, "SELECT COALESCE(MAX(BookingState), 0) AS m FROM user_book "
                                        "WHERE BookId = ?", (bid,))[0]["m"]
                queue_no = int(max_q) + 1
                today = date.today().isoformat()
                if record:
                    # Keep ReturnTime so that past borrowing history is preserved.
                    conn.execute(
                        "UPDATE user_book SET BorrowTime = ?, BorrowState = 0, "
                        "BookingState = ?, UpdateTime = CURRENT_TIMESTAMP "
                        "WHERE StudentId = ? AND BookId = ?", (today, queue_no, sid, bid))
                else:
                    conn.execute(
                        "INSERT INTO user_book (StudentId, BookId, BorrowTime, ReturnTime, "
                        "BorrowState, BookingState) VALUES (?, ?, ?, NULL, 0, ?)",
                        (sid, bid, today, queue_no))
                conn.execute("UPDATE book SET NumBookinged = NumBookinged + 1, "
                             "UpdateTime = CURRENT_TIMESTAMP WHERE BookId = ?", (bid,))
                title = book["BookName"]
        except sqlite3.Error as exc:
            log_error("reserve", str(exc))
            return False, DB_ERROR_MESSAGE
        log_operation("reserve", sid, f"book={bid}, queue={queue_no}")
        return True, (f"Reservation successful! You are number {queue_no} in the queue "
                      f"for '{title}'.")

    def cancel_reservation(self, student_id, book_id):
        sid = self._norm(student_id)
        bid = self._norm(book_id)
        try:
            with db_manager.transaction() as conn:
                record = self._fetch_record(conn, sid, bid)
                if not record or not record["BookingState"] or record["BookingState"] <= 0:
                    return False, "You have no reservation for this book."
                self._release_reservation_slot(conn, bid, record["BookingState"])
                if record["ReturnTime"] is None and record["BorrowState"] == 0:
                    # Never borrowed: no history to keep.
                    conn.execute("DELETE FROM user_book WHERE StudentId = ? AND BookId = ?", (sid, bid))
                else:
                    conn.execute("UPDATE user_book SET BookingState = 0, "
                                 "UpdateTime = CURRENT_TIMESTAMP WHERE StudentId = ? AND BookId = ?",
                                 (sid, bid))
        except sqlite3.Error as exc:
            log_error("cancel reservation", str(exc))
            return False, DB_ERROR_MESSAGE
        log_operation("reservation cancelled", sid, f"book={bid}")
        return True, "Your reservation has been cancelled."

    # ----- queries ---------------------------------------------------------
    @staticmethod
    def _annotate_status(row):
        borrow_date = _parse_date(row.get("BorrowTime"))
        if borrow_date is not None:
            due = borrow_date + timedelta(days=LOAN_PERIOD_DAYS)
            row["DueDate"] = due.isoformat()
            row["Overdue"] = date.today() > due
        else:
            row["DueDate"] = "-"
            row["Overdue"] = False
        return row

    def get_user_history(self, student_id):
        sid = self._norm(student_id)
        rows = db_manager.execute_query(
            "SELECT ub.BookId, b.BookName, ub.BorrowTime, ub.ReturnTime, ub.BorrowState, "
            "ub.BookingState FROM user_book ub LEFT JOIN book b ON b.BookId = ub.BookId "
            "WHERE ub.StudentId = ? ORDER BY ub.BorrowTime DESC", (sid,))
        result = {"borrowed": [], "reserved": [], "returned": []}
        for row in rows:
            if row["BorrowState"] == 1:
                self._annotate_status(row)
                row["Status"] = "Overdue" if row["Overdue"] else "Borrowed"
                result["borrowed"].append(row)
            elif row["BookingState"] and row["BookingState"] > 0:
                row["Status"] = f"Reserved (queue #{row['BookingState']})"
                result["reserved"].append(row)
            else:
                row["Status"] = "Returned"
                result["returned"].append(row)
        return result

    def get_active_loans(self):
        rows = db_manager.execute_query(
            "SELECT ub.StudentId, u.Name, ub.BookId, b.BookName, ub.BorrowTime FROM user_book ub "
            "JOIN user u ON u.StudentId = ub.StudentId JOIN book b ON b.BookId = ub.BookId "
            "WHERE ub.BorrowState = 1 ORDER BY ub.BorrowTime")
        for row in rows:
            self._annotate_status(row)
            row["Status"] = "Overdue" if row["Overdue"] else "Borrowed"
        return rows

    def get_reservations(self):
        return db_manager.execute_query(
            "SELECT ub.BookingState AS QueueNo, ub.StudentId, u.Name, ub.BookId, b.BookName "
            "FROM user_book ub JOIN user u ON u.StudentId = ub.StudentId "
            "JOIN book b ON b.BookId = ub.BookId WHERE ub.BookingState > 0 "
            "ORDER BY ub.BookId, ub.BookingState")


borrow_service = BorrowService()
