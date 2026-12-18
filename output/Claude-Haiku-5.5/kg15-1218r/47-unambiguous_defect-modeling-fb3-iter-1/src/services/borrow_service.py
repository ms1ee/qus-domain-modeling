"""Circulation service: borrowing, returning, reserving and personal records."""
import sqlite3
from datetime import date, timedelta

from config.settings import BORROW_LIMITS, LOAN_PERIOD_DAYS
from services.auth_service import auth_service
from utils.database import db_manager
from utils.logger import log_error, log_operation

DB_ERROR_MESSAGE = "A database error occurred. Please try again later."


class BorrowService:
    @staticmethod
    def calculate_due_date(borrow_time):
        base = date.fromisoformat(str(borrow_time)[:10])
        return (base + timedelta(days=LOAN_PERIOD_DAYS)).isoformat()

    @staticmethod
    def is_overdue(borrow_time, today=None):
        today = today or date.today()
        base = date.fromisoformat(str(borrow_time)[:10])
        return today > base + timedelta(days=LOAN_PERIOD_DAYS)

    @staticmethod
    def _normalize(student_id, book_id):
        """Only check that identifiers are present. Existence is verified against the database,
        so unknown or malformed identifiers are reported as identity or not-found failures."""
        sid = "" if student_id is None else str(student_id).strip()
        bid = "" if book_id is None else str(book_id).strip()
        if not sid:
            return None, None, "Identity verification failed: student ID cannot be empty."
        if not bid:
            return None, None, "Book ID cannot be empty."
        return sid, bid, ""

    @staticmethod
    def _prepare(student_id, book_id):
        """Normalize identifiers and verify the acting user's identity. Returns (sid, bid, error)."""
        sid, bid, err = BorrowService._normalize(student_id, book_id)
        if err:
            return None, None, err
        allowed, msg = auth_service.verify_identity(sid)
        if not allowed:
            return None, None, msg
        return sid, bid, ""

    @staticmethod
    def _user(cur, sid):
        return cur.execute("SELECT * FROM user WHERE StudentId = ?", (sid,)).fetchone()

    @staticmethod
    def _book(cur, bid):
        return cur.execute("SELECT * FROM book WHERE BookId = ?", (bid,)).fetchone()

    @staticmethod
    def _record(cur, sid, bid):
        return cur.execute("SELECT * FROM user_book WHERE StudentId = ? AND BookId = ?",
                           (sid, bid)).fetchone()

    @staticmethod
    def _count(cur, sql, params):
        return cur.execute(sql, params).fetchone()["c"]

    def borrow_book(self, student_id, book_id):
        sid, bid, err = self._prepare(student_id, book_id)
        if err:
            return False, err
        today = date.today().isoformat()
        try:
            with db_manager.transaction() as cur:
                user = self._user(cur, sid)
                if user is None:
                    return False, "Identity verification failed: this student ID is not registered."
                book = self._book(cur, bid)
                if book is None:
                    return False, f"Book '{bid}' does not exist."
                title = book["BookName"]
                record = self._record(cur, sid, bid)
                if record is not None and record["BorrowState"] == 1:
                    return False, f"You have already borrowed '{title}'. Return it before borrowing again."
                limit = BORROW_LIMITS.get(int(user["IsAdmin"] or 0), BORROW_LIMITS[0])
                active = self._count(cur, "SELECT COUNT(*) AS c FROM user_book "
                                          "WHERE StudentId = ? AND BorrowState = 1", (sid,))
                if active >= limit:
                    return False, f"Borrowing limit reached: at most {limit} books can be borrowed at once."
                queued = record is not None and record["BookingState"] > 0
                available = book["NumCanBorrow"]
                if available <= 0:
                    if queued:
                        return False, (f"No copies available yet. You are at position "
                                       f"{record['BookingState']} in the reservation queue.")
                    return False, f"Insufficient stock: no copies of '{title}' are available. You may reserve it."
                if not queued and available - book["NumBookinged"] <= 0:
                    return False, (f"All available copies of '{title}' are reserved for queued readers. "
                                   f"Please reserve it instead.")
                if queued:
                    position = record["BookingState"]
                    cur.execute("UPDATE user_book SET BookingState = BookingState - 1 "
                                "WHERE BookId = ? AND BookingState > ?", (bid, position))
                    cur.execute("UPDATE book SET NumBookinged = NumBookinged - 1 "
                                "WHERE BookId = ? AND NumBookinged > 0", (bid,))
                if record is not None:
                    cur.execute("UPDATE user_book SET BorrowTime = ?, ReturnTime = NULL, "
                                "BorrowState = 1, BookingState = 0 WHERE StudentId = ? AND BookId = ?",
                                (today, sid, bid))
                else:
                    cur.execute("INSERT INTO user_book (StudentId, BookId, BorrowTime, ReturnTime, "
                                "BorrowState, BookingState) VALUES (?, ?, ?, NULL, 1, 0)",
                                (sid, bid, today))
                cur.execute("UPDATE book SET NumCanBorrow = NumCanBorrow - 1 "
                            "WHERE BookId = ? AND NumCanBorrow > 0", (bid,))
        except sqlite3.Error as exc:
            log_error("BORROW", str(exc))
            return False, DB_ERROR_MESSAGE
        log_operation("BORROW", sid, f"book={bid}")
        due = self.calculate_due_date(today)
        return True, f"Borrowing successful! '{title}' is due on {due}."

    def return_book(self, student_id, book_id):
        sid, bid, err = self._prepare(student_id, book_id)
        if err:
            return False, err
        today = date.today().isoformat()
        next_user = None
        title = bid
        try:
            with db_manager.transaction() as cur:
                record = self._record(cur, sid, bid)
                if record is None or record["BorrowState"] != 1:
                    return False, "You do not have this book on loan."
                book = self._book(cur, bid)
                if book is None:
                    return False, "Book record not found."
                title = book["BookName"]
                cur.execute("UPDATE user_book SET ReturnTime = ?, BorrowState = 0 "
                            "WHERE StudentId = ? AND BookId = ?", (today, sid, bid))
                cur.execute("UPDATE book SET NumCanBorrow = MIN(NumCanBorrow + 1, NumStorage) "
                            "WHERE BookId = ?", (bid,))
                head = cur.execute(
                    "SELECT StudentId FROM user_book WHERE BookId = ? AND BookingState > 0 "
                    "AND BorrowState = 0 ORDER BY BookingState LIMIT 1", (bid,)).fetchone()
                if head is not None:
                    next_user = head["StudentId"]
        except sqlite3.Error as exc:
            log_error("RETURN", str(exc))
            return False, DB_ERROR_MESSAGE
        log_operation("RETURN", sid, f"book={bid}")
        message = f"Return successful! '{title}' was returned on {today}."
        if next_user:
            message += f" Reservation queue: student {next_user} has been notified that the book is available."
            log_operation("NOTIFY", next_user, f"book={bid} available for pickup")
        return True, message

    def reserve_book(self, student_id, book_id):
        sid, bid, err = self._prepare(student_id, book_id)
        if err:
            return False, err
        today = date.today().isoformat()
        position = 0
        title = bid
        try:
            with db_manager.transaction() as cur:
                user = self._user(cur, sid)
                if user is None:
                    return False, "Identity verification failed: this student ID is not registered."
                book = self._book(cur, bid)
                if book is None:
                    return False, f"Book '{bid}' does not exist."
                title = book["BookName"]
                record = self._record(cur, sid, bid)
                if record is not None and record["BorrowState"] == 1:
                    return False, "You already have this book on loan."
                if record is not None and record["BookingState"] > 0:
                    return False, (f"You are already in the reservation queue "
                                   f"(position {record['BookingState']}).")
                if book["NumCanBorrow"] - book["NumBookinged"] > 0:
                    return False, f"'{title}' is available now. Please borrow it directly instead of reserving."
                if book["NumBookinged"] >= book["NumStorage"]:
                    return False, "The reservation queue is full: reservations cannot exceed the stock quantity."
                position = book["NumBookinged"] + 1
                if record is not None:
                    cur.execute("UPDATE user_book SET BorrowTime = ?, BorrowState = 0, BookingState = ? "
                                "WHERE StudentId = ? AND BookId = ?", (today, position, sid, bid))
                else:
                    cur.execute("INSERT INTO user_book (StudentId, BookId, BorrowTime, ReturnTime, "
                                "BorrowState, BookingState) VALUES (?, ?, ?, NULL, 0, ?)",
                                (sid, bid, today, position))
                cur.execute("UPDATE book SET NumBookinged = NumBookinged + 1 WHERE BookId = ?", (bid,))
        except sqlite3.Error as exc:
            log_error("RESERVE", str(exc))
            return False, DB_ERROR_MESSAGE
        log_operation("RESERVE", sid, f"book={bid} queue={position}")
        return True, f"Reservation successful for '{title}'. Your queue number is {position}."

    def cancel_reservation(self, student_id, book_id):
        sid, bid, err = self._prepare(student_id, book_id)
        if err:
            return False, err
        try:
            with db_manager.transaction() as cur:
                record = self._record(cur, sid, bid)
                if record is None or record["BookingState"] <= 0 or record["BorrowState"] == 1:
                    return False, "You do not have an active reservation for this book."
                position = record["BookingState"]
                if record["ReturnTime"] is None:
                    cur.execute("DELETE FROM user_book WHERE StudentId = ? AND BookId = ?", (sid, bid))
                else:
                    cur.execute("UPDATE user_book SET BookingState = 0 WHERE StudentId = ? AND BookId = ?",
                                (sid, bid))
                cur.execute("UPDATE user_book SET BookingState = BookingState - 1 "
                            "WHERE BookId = ? AND BookingState > ?", (bid, position))
                cur.execute("UPDATE book SET NumBookinged = NumBookinged - 1 "
                            "WHERE BookId = ? AND NumBookinged > 0", (bid,))
        except sqlite3.Error as exc:
            log_error("CANCEL_RESERVATION", str(exc))
            return False, DB_ERROR_MESSAGE
        log_operation("CANCEL_RESERVATION", sid, f"book={bid}")
        return True, f"Your reservation for book {bid} has been cancelled."

    def get_user_records(self, student_id):
        """Return {'borrowed': [...], 'reserved': [...], 'history': [...]} for a user."""
        sid = (student_id or "").strip()
        result = {"borrowed": [], "reserved": [], "history": []}
        rows = db_manager.execute_query(
            "SELECT ub.BookId, ub.BorrowTime, ub.ReturnTime, ub.BorrowState, ub.BookingState, "
            "b.BookName, b.Auth, b.NumCanBorrow FROM user_book ub "
            "JOIN book b ON b.BookId = ub.BookId WHERE ub.StudentId = ? "
            "ORDER BY ub.BorrowTime DESC, ub.BookId", (sid,))
        today = date.today()
        for row in rows:
            item = {
                "book_id": row["BookId"],
                "book_name": row["BookName"],
                "author": row["Auth"],
                "borrow_time": row["BorrowTime"],
                "return_time": row["ReturnTime"],
                "due_date": None,
                "overdue": False,
                "queue_position": row["BookingState"],
                "ready": False,
            }
            if row["BorrowState"] == 1:
                item["due_date"] = self.calculate_due_date(row["BorrowTime"])
                item["overdue"] = self.is_overdue(row["BorrowTime"], today)
                result["borrowed"].append(item)
            elif row["BookingState"] > 0:
                item["ready"] = row["BookingState"] <= row["NumCanBorrow"]
                result["reserved"].append(item)
            elif row["ReturnTime"]:
                result["history"].append(item)
        return result


borrow_service = BorrowService()
