"""Circulation management: borrowing, returning, reservations and circulation records."""
import sqlite3
from datetime import date, datetime, timedelta

from config.settings import BORROW_LIMIT_ADMIN, BORROW_LIMIT_USER, LOAN_PERIOD_DAYS
from services.auth_service import auth_service
from utils.database import db_manager, fetch_all
from utils.logger import log_error, log_operation

DB_ERROR_MSG = "A database error occurred. Please try again later."


def _today():
    return date.today().isoformat()


def _now():
    return datetime.now().strftime("%Y-%m-%d %H:%M:%S")


class BorrowService:
    @staticmethod
    def _check_identity(student_id):
        """Verify the caller is logged in and acting on their own account."""
        user = auth_service.current_user
        if user is None:
            return None, "You must log in before using circulation functions."
        sid = (student_id or "").strip()
        if sid != user["StudentId"]:
            return None, "Identity check failed: you can only operate on your own account."
        return user, ""

    @staticmethod
    def _get_record(conn, sid, bid):
        rows = fetch_all(conn, "SELECT * FROM user_book WHERE StudentId = ? AND BookId = ?", (sid, bid))
        return rows[0] if rows else None

    @staticmethod
    def _annotate(row):
        """Add DueDate and Overdue fields to a circulation record."""
        item = dict(row)
        try:
            due = date.fromisoformat(str(item["BorrowTime"])) + timedelta(days=LOAN_PERIOD_DAYS)
        except (KeyError, TypeError, ValueError):
            due = None
        item["DueDate"] = due.isoformat() if due else "-"
        item["Overdue"] = bool(due and date.today() > due)
        return item

    def borrow_book(self, student_id, book_id):
        """Borrow a book. Returns (success, message)."""
        user, err = self._check_identity(student_id)
        if user is None:
            return False, err
        sid = user["StudentId"]
        bid = (book_id or "").strip()
        if not bid:
            return False, "Book ID cannot be empty."
        try:
            with db_manager.transaction() as conn:
                account = fetch_all(conn, "SELECT IsAdmin FROM user WHERE StudentId = ?", (sid,))
                if not account:
                    return False, "User account not found."
                is_admin = int(account[0]["IsAdmin"] or 0) == 1
                limit = BORROW_LIMIT_ADMIN if is_admin else BORROW_LIMIT_USER

                books = fetch_all(conn, "SELECT * FROM book WHERE BookId = ?", (bid,))
                if not books:
                    return False, f"Book '{bid}' does not exist."
                book = books[0]

                record = self._get_record(conn, sid, bid)
                if record and record["BorrowState"] == 1:
                    return False, "You have already borrowed this book."

                active = fetch_all(
                    conn,
                    "SELECT COUNT(*) AS c FROM user_book WHERE StudentId = ? AND BorrowState = 1",
                    (sid,),
                )[0]["c"]
                if active >= limit:
                    return False, f"Borrowing limit reached ({limit} books). Please return a book first."

                is_holder = record is not None and (record["BookingState"] or 0) > 0
                if is_holder:
                    head = fetch_all(
                        conn,
                        "SELECT MIN(BookingState) AS m FROM user_book WHERE BookId = ? AND BookingState > 0",
                        (bid,),
                    )[0]["m"]
                    if book["NumCanBorrow"] <= 0:
                        return False, "This book is currently out of stock. Your reservation stays in the queue."
                    if record["BookingState"] != head:
                        return False, (
                            f"Your reservation is queue position {record['BookingState']}. "
                            "Please wait for your turn."
                        )
                else:
                    if book["NumCanBorrow"] <= 0:
                        return False, "This book is out of stock. You can reserve it instead."
                    if book["NumCanBorrow"] - book["NumBookinged"] <= 0:
                        return False, (
                            "All available copies are held for the reservation queue. "
                            "Please reserve this book instead."
                        )

                if is_holder:
                    position = record["BookingState"]
                    conn.execute(
                        "UPDATE book SET NumBookinged = MAX(NumBookinged - 1, 0) WHERE BookId = ?", (bid,)
                    )
                    conn.execute(
                        "UPDATE user_book SET BookingState = 0 WHERE StudentId = ? AND BookId = ?", (sid, bid)
                    )
                    conn.execute(
                        "UPDATE user_book SET BookingState = BookingState - 1 "
                        "WHERE BookId = ? AND BookingState > ?",
                        (bid, position),
                    )

                conn.execute(
                    "UPDATE book SET NumStorage = NumStorage - 1, NumCanBorrow = NumCanBorrow - 1, "
                    "UpdateTime = ? WHERE BookId = ?",
                    (_now(), bid),
                )
                today = _today()
                if record:
                    conn.execute(
                        "UPDATE user_book SET BorrowState = 1, BookingState = 0, BorrowTime = ?, "
                        "ReturnTime = NULL, UpdateTime = ? WHERE StudentId = ? AND BookId = ?",
                        (today, _now(), sid, bid),
                    )
                else:
                    conn.execute(
                        "INSERT INTO user_book (StudentId, BookId, BorrowTime, ReturnTime, BorrowState, "
                        "BookingState, CreateTime, UpdateTime) VALUES (?, ?, ?, NULL, 1, 0, ?, ?)",
                        (sid, bid, today, _now(), _now()),
                    )
                due = (date.today() + timedelta(days=LOAN_PERIOD_DAYS)).isoformat()
                title = book["BookName"]
        except sqlite3.Error as exc:
            log_error("borrow_book", str(exc))
            return False, DB_ERROR_MSG
        log_operation("borrow_book", sid, f"borrowed {bid}; due {due}")
        return True, f"Borrow successful! '{title}' ({bid}) is due on {due}."

    def return_book(self, student_id, book_id):
        """Return a borrowed book. Returns (success, message)."""
        user, err = self._check_identity(student_id)
        if user is None:
            return False, err
        sid = user["StudentId"]
        bid = (book_id or "").strip()
        try:
            with db_manager.transaction() as conn:
                record = self._get_record(conn, sid, bid)
                if not record or record["BorrowState"] != 1:
                    return False, "You have not borrowed this book."
                today = _today()
                conn.execute(
                    "UPDATE user_book SET BorrowState = 0, BookingState = 0, ReturnTime = ?, UpdateTime = ? "
                    "WHERE StudentId = ? AND BookId = ?",
                    (today, _now(), sid, bid),
                )
                conn.execute(
                    "UPDATE book SET NumStorage = NumStorage + 1, NumCanBorrow = NumCanBorrow + 1, "
                    "UpdateTime = ? WHERE BookId = ?",
                    (_now(), bid),
                )
                head = fetch_all(
                    conn,
                    "SELECT StudentId FROM user_book WHERE BookId = ? AND BookingState > 0 "
                    "ORDER BY BookingState LIMIT 1",
                    (bid,),
                )
                book = fetch_all(conn, "SELECT BookName FROM book WHERE BookId = ?", (bid,))
                title = book[0]["BookName"] if book else bid
                borrow_date = date.fromisoformat(str(record["BorrowTime"]))
        except (sqlite3.Error, ValueError) as exc:
            log_error("return_book", str(exc))
            return False, DB_ERROR_MSG

        message = f"Return successful! '{title}' ({bid}) has been returned."
        overdue_days = (date.today() - (borrow_date + timedelta(days=LOAN_PERIOD_DAYS))).days
        if overdue_days > 0:
            message += f" The book was {overdue_days} day(s) overdue."
        log_operation("return_book", sid, f"returned {bid}")
        if head:
            next_user = head[0]["StudentId"]
            log_operation("reservation_notify", next_user, f"book {bid} is available for pickup")
            message += f" Next in queue: {next_user} has been notified."
        return True, message

    def reserve_book(self, student_id, book_id):
        """Join the reservation queue for a book with no available copies. Returns (success, message)."""
        user, err = self._check_identity(student_id)
        if user is None:
            return False, err
        sid = user["StudentId"]
        bid = (book_id or "").strip()
        try:
            with db_manager.transaction() as conn:
                books = fetch_all(conn, "SELECT * FROM book WHERE BookId = ?", (bid,))
                if not books:
                    return False, f"Book '{bid}' does not exist."
                book = books[0]
                record = self._get_record(conn, sid, bid)
                if record and record["BorrowState"] == 1:
                    return False, "You are currently borrowing this book."
                if record and (record["BookingState"] or 0) > 0:
                    return False, f"You are already in the reservation queue at position {record['BookingState']}."
                if book["NumCanBorrow"] - book["NumBookinged"] > 0:
                    return False, "This book is currently available. Please borrow it directly."
                loans = fetch_all(
                    conn,
                    "SELECT COUNT(*) AS c FROM user_book WHERE BookId = ? AND BorrowState = 1",
                    (bid,),
                )[0]["c"]
                total_copies = int(book["NumStorage"] or 0) + int(loans)
                if book["NumBookinged"] >= total_copies:
                    return False, "The reservation queue is full (reservations cannot exceed the stock quantity)."
                position = fetch_all(
                    conn,
                    "SELECT COALESCE(MAX(BookingState), 0) + 1 AS p FROM user_book WHERE BookId = ?",
                    (bid,),
                )[0]["p"]
                now = _now()
                if record:
                    conn.execute(
                        "UPDATE user_book SET BookingState = ?, UpdateTime = ? WHERE StudentId = ? AND BookId = ?",
                        (position, now, sid, bid),
                    )
                else:
                    conn.execute(
                        "INSERT INTO user_book (StudentId, BookId, BorrowTime, ReturnTime, BorrowState, "
                        "BookingState, CreateTime, UpdateTime) VALUES (?, ?, ?, NULL, 0, ?, ?, ?)",
                        (sid, bid, _today(), position, now, now),
                    )
                conn.execute(
                    "UPDATE book SET NumBookinged = NumBookinged + 1, UpdateTime = ? WHERE BookId = ?",
                    (now, bid),
                )
                title = book["BookName"]
        except sqlite3.Error as exc:
            log_error("reserve_book", str(exc))
            return False, DB_ERROR_MSG
        log_operation("reserve_book", sid, f"reserved {bid} at queue position {position}")
        return True, f"Reservation successful for '{title}'. Your queue number is {position}."

    def cancel_reservation(self, student_id, book_id):
        """Leave the reservation queue. Returns (success, message)."""
        user, err = self._check_identity(student_id)
        if user is None:
            return False, err
        sid = user["StudentId"]
        bid = (book_id or "").strip()
        try:
            with db_manager.transaction() as conn:
                record = self._get_record(conn, sid, bid)
                if not record or (record["BookingState"] or 0) <= 0:
                    return False, "You do not have a reservation for this book."
                position = record["BookingState"]
                conn.execute(
                    "UPDATE user_book SET BookingState = 0, UpdateTime = ? WHERE StudentId = ? AND BookId = ?",
                    (_now(), sid, bid),
                )
                conn.execute(
                    "UPDATE user_book SET BookingState = BookingState - 1 WHERE BookId = ? AND BookingState > ?",
                    (bid, position),
                )
                conn.execute(
                    "UPDATE book SET NumBookinged = MAX(NumBookinged - 1, 0), UpdateTime = ? WHERE BookId = ?",
                    (_now(), bid),
                )
        except sqlite3.Error as exc:
            log_error("cancel_reservation", str(exc))
            return False, DB_ERROR_MSG
        log_operation("cancel_reservation", sid, f"cancelled reservation for {bid}")
        return True, "Your reservation has been cancelled."

    def get_user_records(self, student_id):
        """Return {'borrowed': [...], 'reservations': [...], 'history': [...]} for a user."""
        sid = (student_id or "").strip()
        result = {"borrowed": [], "reservations": [], "history": []}
        try:
            rows = db_manager.execute_query(
                "SELECT ub.*, b.BookName AS BookName FROM user_book ub "
                "LEFT JOIN book b ON ub.BookId = b.BookId WHERE ub.StudentId = ? "
                "ORDER BY ub.BorrowTime DESC",
                (sid,),
            )
        except sqlite3.Error:
            return result
        for row in rows:
            if row["BorrowState"] == 1:
                result["borrowed"].append(self._annotate(row))
            elif (row["BookingState"] or 0) > 0:
                result["reservations"].append(dict(row))
            elif row["ReturnTime"]:
                result["history"].append(dict(row))
        return result

    def list_active_loans(self):
        """All currently borrowed books with due dates and overdue flags."""
        try:
            rows = db_manager.execute_query(
                "SELECT ub.StudentId, ub.BookId, ub.BorrowTime, b.BookName AS BookName "
                "FROM user_book ub LEFT JOIN book b ON ub.BookId = b.BookId "
                "WHERE ub.BorrowState = 1 ORDER BY ub.BorrowTime"
            )
        except sqlite3.Error:
            return []
        return [self._annotate(row) for row in rows]

    def list_reservations(self):
        """All reservation queue entries ordered by book and queue position."""
        try:
            return db_manager.execute_query(
                "SELECT ub.BookId, ub.StudentId, ub.BookingState, b.BookName AS BookName "
                "FROM user_book ub LEFT JOIN book b ON ub.BookId = b.BookId "
                "WHERE ub.BookingState > 0 ORDER BY ub.BookId, ub.BookingState"
            )
        except sqlite3.Error:
            return []

    def count_active_loans(self):
        try:
            return int(db_manager.execute_query(
                "SELECT COUNT(*) AS c FROM user_book WHERE BorrowState = 1")[0]["c"])
        except (sqlite3.Error, IndexError, KeyError):
            return 0

    def count_reservations(self):
        try:
            return int(db_manager.execute_query(
                "SELECT COUNT(*) AS c FROM user_book WHERE BookingState > 0")[0]["c"])
        except (sqlite3.Error, IndexError, KeyError):
            return 0


borrow_service = BorrowService()
