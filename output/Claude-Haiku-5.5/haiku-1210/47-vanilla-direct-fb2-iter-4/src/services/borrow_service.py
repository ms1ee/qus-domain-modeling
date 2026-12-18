"""Circulation service: borrowing, returning and reserving books."""
from datetime import date, datetime, timedelta

from config.settings import (
    LOAN_PERIOD_DAYS,
    MAX_LOANS_ADMIN,
    MAX_LOANS_USER,
    MAX_RESERVATIONS_PER_BOOK,
)
from services.auth_service import auth_service
from utils.database import db_manager, fetch_one
from utils.logger import log_error, log_operation, log_system_event

DATE_FORMAT = "%Y-%m-%d"
DB_ERROR = "The operation failed because of a database error. No changes were saved."


def _norm(value):
    return "" if value is None else str(value).strip()


def _parse_date(text):
    try:
        return datetime.strptime(str(text), DATE_FORMAT).date()
    except (TypeError, ValueError):
        return None


class BorrowService:
    # ------------------------------------------------------------------ helpers
    @staticmethod
    def _check_login(student_id):
        current = auth_service.current_user
        if current is None:
            return False, "Authentication required: please log in before using circulation functions."
        if str(current.get("StudentId")) != student_id:
            return False, "Access denied: circulation operations are limited to your own account."
        return True, ""

    @staticmethod
    def _remove_from_queue(conn, book_id, position):
        """Remove a reservation at `position`, shifting later queue entries forward."""
        conn.execute(
            "UPDATE user_book SET BookingState = BookingState - 1 WHERE BookId = ? AND BookingState > ?",
            (book_id, position),
        )
        conn.execute(
            "UPDATE book SET NumBookinged = CASE WHEN NumBookinged > 0 THEN NumBookinged - 1 ELSE 0 END "
            "WHERE BookId = ?",
            (book_id,),
        )

    @staticmethod
    def _enrich(row):
        borrow_date = _parse_date(row.get("BorrowTime"))
        due = borrow_date + timedelta(days=LOAN_PERIOD_DAYS) if borrow_date else None
        row["DueDate"] = due.isoformat() if due else ""
        overdue = bool(due and row.get("BorrowState") == 1 and date.today() > due)
        row["Overdue"] = "Yes" if overdue else "No"
        return row

    # --------------------------------------------------------------- operations
    def borrow_book(self, student_id, book_id):
        """Borrow a book. Returns (bool success, str message)."""
        sid, bid = _norm(student_id), _norm(book_id)
        ok, message = self._check_login(sid)
        if not ok:
            log_operation("BORROW_DENIED", sid or "unknown", message)
            return False, message
        if not sid or not bid:
            return False, "Student ID and Book ID are required."
        try:
            with db_manager.transaction() as conn:
                user = fetch_one(conn, "SELECT * FROM user WHERE StudentId = ?", (sid,))
                if user is None:
                    return False, "User not found."
                book = fetch_one(conn, "SELECT * FROM book WHERE BookId = ?", (bid,))
                if book is None:
                    return False, "Book not found."
                if int(book["NumCanBorrow"] or 0) <= 0:
                    return False, (f"Insufficient stock: '{book['BookName']}' has no copies available. "
                                   "You can reserve it instead.")
                record = fetch_one(conn, "SELECT * FROM user_book WHERE StudentId = ? AND BookId = ?", (sid, bid))
                if record is not None and record["BorrowState"] == 1:
                    return False, "You have already borrowed this book."
                is_admin = int(user.get("IsAdmin") or 0) == 1
                limit = MAX_LOANS_ADMIN if is_admin else MAX_LOANS_USER
                loans = fetch_one(
                    conn, "SELECT COUNT(*) AS cnt FROM user_book WHERE StudentId = ? AND BorrowState = 1", (sid,)
                )["cnt"]
                if loans >= limit:
                    return False, f"Borrowing limit reached: you may hold at most {limit} books at a time."
                cursor = conn.execute(
                    "UPDATE book SET NumStorage = NumStorage - 1, NumCanBorrow = NumCanBorrow - 1, "
                    "UpdateTime = CURRENT_TIMESTAMP WHERE BookId = ? AND NumCanBorrow > 0",
                    (bid,),
                )
                if cursor.rowcount != 1:
                    return False, "Insufficient stock: the book is no longer available."
                today = date.today().isoformat()
                if record is not None and record["BookingState"] and record["BookingState"] > 0:
                    self._remove_from_queue(conn, bid, record["BookingState"])
                if record is not None:
                    conn.execute(
                        "UPDATE user_book SET BorrowTime = ?, ReturnTime = NULL, BorrowState = 1, "
                        "BookingState = 0, UpdateTime = CURRENT_TIMESTAMP WHERE StudentId = ? AND BookId = ?",
                        (today, sid, bid),
                    )
                else:
                    conn.execute(
                        "INSERT INTO user_book (StudentId, BookId, BorrowTime, ReturnTime, BorrowState, BookingState) "
                        "VALUES (?, ?, ?, NULL, 1, 0)",
                        (sid, bid, today),
                    )
            due = (date.today() + timedelta(days=LOAN_PERIOD_DAYS)).isoformat()
            log_operation("BORROW_BOOK", sid, f"Borrowed {bid}")
            return True, (f"Borrowed '{book['BookName']}' successfully. Borrow date: {today}, "
                          f"due date: {due}. Books on loan: {loans + 1}/{limit}.")
        except Exception as exc:
            log_error("BORROW_BOOK", str(exc))
            return False, DB_ERROR

    def return_book(self, student_id, book_id):
        """Return a borrowed book. Returns (bool success, str message)."""
        sid, bid = _norm(student_id), _norm(book_id)
        ok, message = self._check_login(sid)
        if not ok:
            log_operation("RETURN_DENIED", sid or "unknown", message)
            return False, message
        if not sid or not bid:
            return False, "Student ID and Book ID are required."
        try:
            with db_manager.transaction() as conn:
                record = fetch_one(conn, "SELECT * FROM user_book WHERE StudentId = ? AND BookId = ?", (sid, bid))
                if record is None or record["BorrowState"] != 1:
                    return False, "You do not have this book on loan."
                book = fetch_one(conn, "SELECT BookName FROM book WHERE BookId = ?", (bid,))
                today = date.today()
                borrow_date = _parse_date(record["BorrowTime"])
                conn.execute(
                    "UPDATE user_book SET BorrowState = 0, ReturnTime = ?, UpdateTime = CURRENT_TIMESTAMP "
                    "WHERE StudentId = ? AND BookId = ?",
                    (today.isoformat(), sid, bid),
                )
                conn.execute(
                    "UPDATE book SET NumStorage = NumStorage + 1, NumCanBorrow = NumCanBorrow + 1, "
                    "UpdateTime = CURRENT_TIMESTAMP WHERE BookId = ?",
                    (bid,),
                )
                next_user = fetch_one(
                    conn,
                    "SELECT StudentId FROM user_book WHERE BookId = ? AND BookingState > 0 "
                    "ORDER BY BookingState LIMIT 1",
                    (bid,),
                )
            title = book["BookName"] if book else bid
            message = f"Book '{title}' returned successfully on {today.isoformat()}."
            if borrow_date:
                due = borrow_date + timedelta(days=LOAN_PERIOD_DAYS)
                if today > due:
                    message += f" Note: the return is {(today - due).days} day(s) overdue."
            if next_user:
                holder = next_user["StudentId"]
                message += f" The next user in the reservation queue ({holder}) has been notified."
                log_system_event("RESERVATION_NOTICE", f"Book {bid} returned; notified {holder}")
            log_operation("RETURN_BOOK", sid, f"Returned {bid}")
            return True, message
        except Exception as exc:
            log_error("RETURN_BOOK", str(exc))
            return False, DB_ERROR

    def reserve_book(self, student_id, book_id):
        """Join the reservation queue for an out-of-stock book. Returns (bool, str)."""
        sid, bid = _norm(student_id), _norm(book_id)
        ok, message = self._check_login(sid)
        if not ok:
            return False, message
        if not sid or not bid:
            return False, "Student ID and Book ID are required."
        try:
            with db_manager.transaction() as conn:
                if fetch_one(conn, "SELECT StudentId FROM user WHERE StudentId = ?", (sid,)) is None:
                    return False, "User not found."
                book = fetch_one(conn, "SELECT * FROM book WHERE BookId = ?", (bid,))
                if book is None:
                    return False, "Book not found."
                if int(book["NumCanBorrow"] or 0) > 0:
                    return False, "This book is currently available. Please borrow it directly instead of reserving."
                record = fetch_one(conn, "SELECT * FROM user_book WHERE StudentId = ? AND BookId = ?", (sid, bid))
                if record is not None and record["BorrowState"] == 1:
                    return False, "You have already borrowed this book."
                if record is not None and record["BookingState"] and record["BookingState"] > 0:
                    return False, (f"You have already reserved this book (queue number "
                                   f"{record['BookingState']}).")
                waiting = fetch_one(
                    conn, "SELECT COUNT(*) AS cnt FROM user_book WHERE BookId = ? AND BookingState > 0", (bid,)
                )["cnt"]
                if waiting >= MAX_RESERVATIONS_PER_BOOK:
                    return False, "The reservation queue for this book is full."
                position = waiting + 1
                if record is not None:
                    conn.execute(
                        "UPDATE user_book SET BookingState = ?, UpdateTime = CURRENT_TIMESTAMP "
                        "WHERE StudentId = ? AND BookId = ?",
                        (position, sid, bid),
                    )
                else:
                    conn.execute(
                        "INSERT INTO user_book (StudentId, BookId, BorrowTime, ReturnTime, BorrowState, BookingState) "
                        "VALUES (?, ?, ?, NULL, 0, ?)",
                        (sid, bid, date.today().isoformat(), position),
                    )
                conn.execute("UPDATE book SET NumBookinged = NumBookinged + 1 WHERE BookId = ?", (bid,))
            log_operation("RESERVE_BOOK", sid, f"Reserved {bid} at queue position {position}")
            return True, f"Reservation successful for '{book['BookName']}'. Your queue number is {position}."
        except Exception as exc:
            log_error("RESERVE_BOOK", str(exc))
            return False, DB_ERROR

    def cancel_reservation(self, student_id, book_id):
        """Cancel an active reservation. Returns (bool, str)."""
        sid, bid = _norm(student_id), _norm(book_id)
        ok, message = self._check_login(sid)
        if not ok:
            return False, message
        try:
            with db_manager.transaction() as conn:
                record = fetch_one(conn, "SELECT * FROM user_book WHERE StudentId = ? AND BookId = ?", (sid, bid))
                if record is None or not record["BookingState"] or record["BookingState"] <= 0:
                    return False, "You have no active reservation for this book."
                position = record["BookingState"]
                self._remove_from_queue(conn, bid, position)
                if record["ReturnTime"] is None and record["BorrowState"] == 0:
                    conn.execute("DELETE FROM user_book WHERE StudentId = ? AND BookId = ?", (sid, bid))
                else:
                    conn.execute(
                        "UPDATE user_book SET BookingState = 0 WHERE StudentId = ? AND BookId = ?", (sid, bid)
                    )
            log_operation("CANCEL_RESERVATION", sid, f"Cancelled reservation for {bid}")
            return True, "Your reservation has been cancelled."
        except Exception as exc:
            log_error("CANCEL_RESERVATION", str(exc))
            return False, DB_ERROR

    def get_ready_reservations(self, student_id):
        """Reservations at the head of the queue whose book is now available."""
        return db_manager.execute_query(
            "SELECT u.BookId, b.BookName FROM user_book u JOIN book b ON b.BookId = u.BookId "
            "WHERE u.StudentId = ? AND u.BookingState = 1 AND b.NumCanBorrow > 0",
            (_norm(student_id),),
        )

    def get_user_circulation(self, student_id):
        """Return {'borrowed': [...], 'reserved': [...], 'returned': [...]} for a user."""
        result = {"borrowed": [], "reserved": [], "returned": []}
        rows = db_manager.execute_query(
            "SELECT u.BookId, b.BookName, b.Auth, u.BorrowTime, u.ReturnTime, u.BorrowState, u.BookingState "
            "FROM user_book u JOIN book b ON b.BookId = u.BookId WHERE u.StudentId = ? "
            "ORDER BY u.BorrowTime DESC",
            (_norm(student_id),),
        )
        for row in rows:
            if row["BorrowState"] == 1:
                result["borrowed"].append(self._enrich(row))
            elif row["BookingState"] and row["BookingState"] > 0:
                row["QueuePosition"] = row["BookingState"]
                result["reserved"].append(row)
            elif row["ReturnTime"]:
                result["returned"].append(row)
        return result

    def get_active_loans(self):
        """All current loans with due dates and overdue flags."""
        rows = db_manager.execute_query(
            "SELECT u.StudentId, u.BookId, b.BookName, u.BorrowTime, u.BorrowState FROM user_book u "
            "JOIN book b ON b.BookId = u.BookId WHERE u.BorrowState = 1 ORDER BY u.BorrowTime"
        )
        return [self._enrich(row) for row in rows]

    def get_overdue_loans(self):
        return [row for row in self.get_active_loans() if row["Overdue"] == "Yes"]

    def get_reservation_queue(self):
        return db_manager.execute_query(
            "SELECT u.BookId, b.BookName, u.StudentId, u.BookingState AS QueuePosition FROM user_book u "
            "JOIN book b ON b.BookId = u.BookId WHERE u.BookingState > 0 ORDER BY u.BookId, u.BookingState"
        )

    def get_circulation_frequency(self):
        """Books ranked by number of users who have borrowed them (highest first)."""
        rows = db_manager.execute_query(
            "SELECT b.BookId, b.BookName, (SELECT COUNT(*) FROM user_book u WHERE u.BookId = b.BookId "
            "AND (u.BorrowState = 1 OR u.ReturnTime IS NOT NULL)) AS Frequency FROM book b "
            "ORDER BY Frequency DESC, b.BookName"
        )
        return rows


borrow_service = BorrowService()
