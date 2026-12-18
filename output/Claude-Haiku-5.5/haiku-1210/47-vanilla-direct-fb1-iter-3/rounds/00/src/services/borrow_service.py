"""Circulation services: borrowing, returning, reservations and personal circulation history."""
import datetime

from config.settings import BORROW_LIMITS, LOAN_PERIOD_DAYS
from services.auth_service import auth_service
from services.common import (count_reservations, count_user_loans, fetch_one, has_value,
                             refresh_inventory)
from utils.database import DB_ERRORS, db_manager
from utils.logger import log_error, log_operation


def _today():
    return datetime.date.today()


def _parse_date(text):
    if not text:
        return None
    try:
        return datetime.date.fromisoformat(str(text)[:10])
    except ValueError:
        return None


def _annotate(row):
    """Add DueDate (YYYY-MM-DD) and Overdue flags to a circulation record."""
    item = dict(row)
    active = int(row.get("BorrowState") or 0) == 1
    borrowed = _parse_date(row.get("BorrowTime"))
    due = borrowed + datetime.timedelta(days=LOAN_PERIOD_DAYS) if borrowed else None
    item["DueDate"] = due.isoformat() if due else ""
    item["Overdue"] = bool(active and due is not None and _today() > due)
    return item


class BorrowService:
    """Business rules for borrowing, returning and reserving books."""

    def _authorize(self, student_id):
        if not auth_service.is_logged_in():
            return False, "You must log in before using circulation functions."
        if not has_value(student_id):
            return False, "Student ID cannot be empty."
        if not auth_service.can_act_for(student_id):
            return False, "Permission denied: you can only operate on your own account."
        return True, ""

    def borrow_book(self, student_id, book_id):
        """Borrow a book. Returns (bool success, str message)."""
        ok, message = self._authorize(student_id)
        if not ok:
            return False, message
        if not has_value(book_id):
            return False, "Book ID cannot be empty."
        sid = str(student_id).strip()
        bid = str(book_id).strip()
        try:
            with db_manager.transaction() as conn:
                user = fetch_one(conn, "SELECT StudentId, IsAdmin FROM user WHERE StudentId = ?", (sid,))
                if user is None:
                    return False, f"User {sid} does not exist."
                book = fetch_one(conn, "SELECT * FROM book WHERE BookId = ?", (bid,))
                if book is None:
                    return False, f"Book {bid} does not exist."
                record = fetch_one(conn, "SELECT * FROM user_book WHERE StudentId = ? AND BookId = ?", (sid, bid))
                if record is not None and int(record["BorrowState"] or 0) == 1:
                    return False, "This book has already been borrowed by you and has not been returned."
                role = "admin" if int(user["IsAdmin"] or 0) == 1 else "user"
                limit = BORROW_LIMITS[role]
                loans = count_user_loans(conn, sid)
                if loans >= limit:
                    return False, (f"Borrowing limit reached: {role} accounts may hold at most {limit} books "
                                   f"({loans} currently borrowed).")
                available = int(book["NumCanBorrow"] or 0)
                if available <= 0:
                    return False, (f"'{book['BookName']}' is out of stock. "
                                   f"You can reserve it to join the waiting queue.")
                reserved_position = int(record["BookingState"] or 0) if record is not None else 0
                ahead = reserved_position - 1 if reserved_position > 0 else int(book["NumBookinged"] or 0)
                if available <= ahead:
                    return False, "All available copies are held for users ahead of you in the reservation queue."
                today = _today()
                if record is not None:
                    conn.execute(
                        "UPDATE user_book SET BorrowTime = ?, ReturnTime = NULL, BorrowState = 1, "
                        "BookingState = 0, UpdateTime = CURRENT_TIMESTAMP WHERE StudentId = ? AND BookId = ?",
                        (today.isoformat(), sid, bid))
                else:
                    conn.execute(
                        "INSERT INTO user_book (StudentId, BookId, BorrowTime, ReturnTime, BorrowState, BookingState) "
                        "VALUES (?, ?, ?, NULL, 1, 0)", (sid, bid, today.isoformat()))
                refresh_inventory(conn, bid)
                title = book["BookName"]
        except DB_ERRORS as exc:
            log_error("BORROW", f"{exc}")
            return False, "Borrowing failed due to a database error. Please try again."
        due = today + datetime.timedelta(days=LOAN_PERIOD_DAYS)
        log_operation("BORROW", sid, f"book={bid} due={due.isoformat()}")
        return True, (f"Borrowed '{title}' successfully. Borrow date: {today.isoformat()}, "
                      f"due date: {due.isoformat()}.")

    def return_book(self, student_id, book_id):
        """Return a borrowed book and notify the next reservation holder. Returns (bool, message)."""
        ok, message = self._authorize(student_id)
        if not ok:
            return False, message
        if not has_value(book_id):
            return False, "Book ID cannot be empty."
        sid = str(student_id).strip()
        bid = str(book_id).strip()
        try:
            with db_manager.transaction() as conn:
                record = fetch_one(conn, "SELECT * FROM user_book WHERE StudentId = ? AND BookId = ?", (sid, bid))
                if record is None or int(record["BorrowState"] or 0) != 1:
                    return False, "No active loan of this book was found for this user."
                book = fetch_one(conn, "SELECT BookName FROM book WHERE BookId = ?", (bid,))
                today = _today().isoformat()
                conn.execute(
                    "UPDATE user_book SET BorrowState = 0, BookingState = 0, ReturnTime = ?, "
                    "UpdateTime = CURRENT_TIMESTAMP WHERE StudentId = ? AND BookId = ?", (today, sid, bid))
                refresh_inventory(conn, bid)
                next_user = fetch_one(conn, "SELECT StudentId FROM user_book WHERE BookId = ? "
                                            "AND BorrowState = 0 AND BookingState = 1", (bid,))
                title = book["BookName"] if book else bid
        except DB_ERRORS as exc:
            log_error("RETURN", f"{exc}")
            return False, "Return failed due to a database error. Please try again."
        result = f"Returned '{title}' successfully on {today}. Inventory has been updated."
        log_operation("RETURN", sid, f"book={bid}")
        if next_user is not None:
            next_sid = next_user["StudentId"]
            result += (f" Notification: student {next_sid} is first in the reservation queue "
                       f"and can borrow this book now.")
            log_operation("RESERVATION_NOTICE", next_sid, f"book={bid} available for reserved pickup")
        return True, result

    def reserve_book(self, student_id, book_id):
        """Join the reservation queue for an out-of-stock book. Returns (bool, message incl. queue number)."""
        ok, message = self._authorize(student_id)
        if not ok:
            return False, message
        if not has_value(book_id):
            return False, "Book ID cannot be empty."
        sid = str(student_id).strip()
        bid = str(book_id).strip()
        try:
            with db_manager.transaction() as conn:
                user = fetch_one(conn, "SELECT StudentId FROM user WHERE StudentId = ?", (sid,))
                if user is None:
                    return False, f"User {sid} does not exist."
                book = fetch_one(conn, "SELECT * FROM book WHERE BookId = ?", (bid,))
                if book is None:
                    return False, f"Book {bid} does not exist."
                record = fetch_one(conn, "SELECT * FROM user_book WHERE StudentId = ? AND BookId = ?", (sid, bid))
                if record is not None and int(record["BorrowState"] or 0) == 1:
                    return False, "This book has already been borrowed by you."
                if record is not None and int(record["BookingState"] or 0) > 0:
                    return False, (f"You are already in the reservation queue for this book "
                                   f"(queue number {record['BookingState']}).")
                if int(book["NumCanBorrow"] or 0) > 0:
                    return False, "Copies are currently available. Please borrow the book directly."
                queued = count_reservations(conn, bid)
                storage = int(book["NumStorage"] or 0)
                if queued >= storage:
                    return False, "The reservation queue is full (reservations cannot exceed the stock quantity)."
                position = queued + 1
                today = _today().isoformat()
                if record is not None:
                    conn.execute(
                        "UPDATE user_book SET BorrowTime = ?, ReturnTime = NULL, BorrowState = 0, "
                        "BookingState = ?, UpdateTime = CURRENT_TIMESTAMP WHERE StudentId = ? AND BookId = ?",
                        (today, position, sid, bid))
                else:
                    conn.execute(
                        "INSERT INTO user_book (StudentId, BookId, BorrowTime, ReturnTime, BorrowState, BookingState) "
                        "VALUES (?, ?, ?, NULL, 0, ?)", (sid, bid, today, position))
                refresh_inventory(conn, bid)
                saved = fetch_one(conn, "SELECT BookingState FROM user_book WHERE StudentId = ? AND BookId = ?",
                                  (sid, bid))
                queue_number = int(saved["BookingState"])
                title = book["BookName"]
        except DB_ERRORS as exc:
            log_error("RESERVE", f"{exc}")
            return False, "Reservation failed due to a database error. Please try again."
        log_operation("RESERVE", sid, f"book={bid} queue={queue_number}")
        return True, (f"Reserved '{title}' successfully. Your queue number is {queue_number}. "
                      f"A copy will be held for you in queue order.")

    def get_user_history(self, student_id):
        """Return current loans, reservations and past records for a user, or None if not allowed."""
        ok, _message = self._authorize(student_id)
        if not ok:
            return None
        sid = str(student_id).strip()
        rows = db_manager.execute_query(
            "SELECT ub.StudentId, ub.BookId, ub.BorrowTime, ub.ReturnTime, ub.BorrowState, ub.BookingState, "
            "b.BookName, b.Auth FROM user_book ub JOIN book b ON b.BookId = ub.BookId "
            "WHERE ub.StudentId = ? ORDER BY ub.BorrowTime DESC, ub.BookId", (sid,))
        result = {"current": [], "reservations": [], "history": []}
        for row in rows:
            item = _annotate(row)
            if int(row["BorrowState"] or 0) == 1:
                result["current"].append(item)
            elif int(row["BookingState"] or 0) > 0:
                result["reservations"].append(item)
            elif row["ReturnTime"]:
                result["history"].append(item)
        return result

    def get_active_loans(self):
        """Return all books currently on loan with borrower details and due dates."""
        rows = db_manager.execute_query(
            "SELECT ub.StudentId, u.Name, ub.BookId, b.BookName, ub.BorrowTime, ub.BorrowState, ub.BookingState "
            "FROM user_book ub JOIN user u ON u.StudentId = ub.StudentId "
            "JOIN book b ON b.BookId = ub.BookId WHERE ub.BorrowState = 1 ORDER BY ub.BorrowTime")
        return [_annotate(row) for row in rows]


borrow_service = BorrowService()
