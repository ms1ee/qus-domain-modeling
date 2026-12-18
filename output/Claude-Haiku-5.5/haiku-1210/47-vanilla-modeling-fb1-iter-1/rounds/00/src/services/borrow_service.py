"""Borrowing, returning and reservation with business-rule checks."""
from datetime import date, timedelta

from config.settings import (LOAN_PERIOD_DAYS, MAX_BORROW_ADMIN, MAX_BORROW_USER,
                             MAX_RESERVATIONS_PER_BOOK)
from services.auth_service import auth_service
from services.book_service import shift_queue_after, sync_book_inventory
from utils.database import DatabaseError, db_manager
from utils.logger import log_operation
from utils.validators import clean, validator


class BorrowService:
    def _check_identity(self, student_id):
        current = auth_service.current_user
        if current is None:
            return False, "Access denied: please log in first."
        if current.studentId != student_id and not current.is_admin:
            return False, "Access denied: you can only manage your own borrowing records."
        return True, ""

    def _precheck(self, student_id, book_id):
        sid = clean(student_id)
        bid = clean(book_id)
        ok, msg = self._check_identity(sid)
        if not ok:
            return None, None, msg
        ok, msg = validator.validate_student_id(sid)
        if not ok:
            return None, None, msg
        if not bid:
            return None, None, "Book ID cannot be empty."
        return sid, bid, ""

    def borrow_book(self, student_id, book_id):
        sid, bid, msg = self._precheck(student_id, book_id)
        if sid is None:
            return False, msg
        today = date.today()
        title = bid
        try:
            with db_manager.transaction() as conn:
                user = conn.execute("SELECT IsAdmin FROM user WHERE StudentId = ?", (sid,)).fetchone()
                if user is None:
                    return False, "User not found."
                book = conn.execute(
                    "SELECT BookName, NumStorage, NumCanBorrow, NumBookinged FROM book WHERE BookId = ?",
                    (bid,),
                ).fetchone()
                if book is None:
                    return False, "Book not found."
                title = book["BookName"]
                record = conn.execute(
                    "SELECT BorrowState, BookingState FROM user_book WHERE StudentId = ? AND BookId = ?",
                    (sid, bid),
                ).fetchone()
                # Inventory check
                if book["NumStorage"] <= 0 or book["NumCanBorrow"] <= 0:
                    return False, f"'{title}' is out of stock. You can reserve it instead."
                # Duplicate borrowing check
                if record is not None and record["BorrowState"] == 1:
                    return False, "You have already borrowed this book."
                # Borrowing limit check
                active = conn.execute(
                    "SELECT COUNT(*) AS c FROM user_book WHERE StudentId = ? AND BorrowState = 1", (sid,)
                ).fetchone()["c"]
                limit = MAX_BORROW_ADMIN if user["IsAdmin"] else MAX_BORROW_USER
                if active >= limit:
                    return False, f"Borrowing limit reached: at most {limit} books at a time."
                # Reservation priority
                my_pos = int(record["BookingState"] or 0) if record is not None else 0
                copies = int(book["NumCanBorrow"])
                queued = int(book["NumBookinged"])
                if my_pos == 0 and copies <= queued:
                    return False, ("All available copies are reserved for queued users. "
                                   "Please reserve this book instead.")
                if my_pos > 0 and copies <= my_pos - 1:
                    return False, "Earlier reservations have priority for the available copies."

                today_s = today.isoformat()
                if record is not None:
                    conn.execute(
                        "UPDATE user_book SET BorrowTime = ?, ReturnTime = NULL, BorrowState = 1, "
                        "BookingState = 0 WHERE StudentId = ? AND BookId = ?",
                        (today_s, sid, bid),
                    )
                else:
                    conn.execute(
                        "INSERT INTO user_book (StudentId, BookId, BorrowTime, ReturnTime, BorrowState, "
                        "BookingState) VALUES (?, ?, ?, NULL, 1, 0)",
                        (sid, bid, today_s),
                    )
                if my_pos > 0:
                    shift_queue_after(conn, bid, my_pos)
                conn.execute("UPDATE book SET NumStorage = NumStorage - 1 WHERE BookId = ?", (bid,))
                sync_book_inventory(conn, bid)
        except DatabaseError as exc:
            return False, str(exc)
        due = (today + timedelta(days=LOAN_PERIOD_DAYS)).isoformat()
        log_operation("BORROW", sid, f"Borrowed book {bid}; due {due}")
        return True, f"Borrowing successful! '{title}' ({bid}) is due on {due}."

    def return_book(self, student_id, book_id):
        sid, bid, msg = self._precheck(student_id, book_id)
        if sid is None:
            return False, msg
        today_s = date.today().isoformat()
        try:
            with db_manager.transaction() as conn:
                record = conn.execute(
                    "SELECT BorrowState FROM user_book WHERE StudentId = ? AND BookId = ?", (sid, bid)
                ).fetchone()
                if record is None or record["BorrowState"] != 1:
                    return False, "No active loan of this book was found for this student."
                book = conn.execute("SELECT BookName FROM book WHERE BookId = ?", (bid,)).fetchone()
                if book is None:
                    return False, "Book not found."
                title = book["BookName"]
                conn.execute(
                    "UPDATE user_book SET BorrowState = 0, ReturnTime = ?, BookingState = 0 "
                    "WHERE StudentId = ? AND BookId = ?",
                    (today_s, sid, bid),
                )
                conn.execute("UPDATE book SET NumStorage = NumStorage + 1 WHERE BookId = ?", (bid,))
                sync_book_inventory(conn, bid)
                head = conn.execute(
                    "SELECT StudentId FROM user_book WHERE BookId = ? AND BookingState > 0 "
                    "ORDER BY BookingState LIMIT 1",
                    (bid,),
                ).fetchone()
                next_student = head["StudentId"] if head is not None else None
        except DatabaseError as exc:
            return False, str(exc)
        message = f"Return successful! '{title}' ({bid}) was returned on {today_s}."
        if next_student:
            log_operation("NOTIFY", next_student, f"Reserved book {bid} is now available")
            message += f" Next reserved user notified: {next_student}."
        log_operation("RETURN", sid, f"Returned book {bid}")
        return True, message

    def reserve_book(self, student_id, book_id):
        sid, bid, msg = self._precheck(student_id, book_id)
        if sid is None:
            return False, msg
        today_s = date.today().isoformat()
        try:
            with db_manager.transaction() as conn:
                if conn.execute("SELECT 1 FROM user WHERE StudentId = ?", (sid,)).fetchone() is None:
                    return False, "User not found."
                book = conn.execute(
                    "SELECT BookName, NumCanBorrow, NumBookinged FROM book WHERE BookId = ?", (bid,)
                ).fetchone()
                if book is None:
                    return False, "Book not found."
                title = book["BookName"]
                record = conn.execute(
                    "SELECT BorrowState, BookingState FROM user_book WHERE StudentId = ? AND BookId = ?",
                    (sid, bid),
                ).fetchone()
                if record is not None and record["BorrowState"] == 1:
                    return False, "You are currently borrowing this book; you cannot reserve it."
                if record is not None and record["BookingState"] > 0:
                    return False, (f"You are already in the reservation queue at position "
                                   f"{record['BookingState']}.")
                copies = int(book["NumCanBorrow"])
                queued = int(book["NumBookinged"])
                if copies > queued:
                    return False, "This book is available now. Please borrow it directly."
                if queued >= MAX_RESERVATIONS_PER_BOOK:
                    return False, "The reservation queue for this book is full."
                pos = conn.execute(
                    "SELECT COALESCE(MAX(BookingState), 0) + 1 AS pos FROM user_book "
                    "WHERE BookId = ? AND BookingState > 0",
                    (bid,),
                ).fetchone()["pos"]
                if record is not None:
                    conn.execute(
                        "UPDATE user_book SET BookingState = ? WHERE StudentId = ? AND BookId = ?",
                        (pos, sid, bid),
                    )
                else:
                    conn.execute(
                        "INSERT INTO user_book (StudentId, BookId, BorrowTime, ReturnTime, BorrowState, "
                        "BookingState) VALUES (?, ?, ?, NULL, 0, ?)",
                        (sid, bid, today_s, pos),
                    )
                sync_book_inventory(conn, bid)
        except DatabaseError as exc:
            return False, str(exc)
        log_operation("RESERVE", sid, f"Reserved book {bid} at queue position {pos}")
        return True, (f"Reservation successful! You are number {pos} in the queue for '{title}'. "
                      f"Your queue number is {pos}.")

    def cancel_reservation(self, student_id, book_id):
        sid, bid, msg = self._precheck(student_id, book_id)
        if sid is None:
            return False, msg
        try:
            with db_manager.transaction() as conn:
                record = conn.execute(
                    "SELECT BookingState, ReturnTime FROM user_book WHERE StudentId = ? AND BookId = ?",
                    (sid, bid),
                ).fetchone()
                if record is None or not record["BookingState"]:
                    return False, "You have no reservation for this book."
                position = int(record["BookingState"])
                if record["ReturnTime"] is None:
                    conn.execute("DELETE FROM user_book WHERE StudentId = ? AND BookId = ? AND BorrowState = 0",
                                 (sid, bid))
                else:
                    conn.execute("UPDATE user_book SET BookingState = 0 WHERE StudentId = ? AND BookId = ?",
                                 (sid, bid))
                shift_queue_after(conn, bid, position)
                sync_book_inventory(conn, bid)
        except DatabaseError as exc:
            return False, str(exc)
        log_operation("CANCEL_RESERVATION", sid, f"Cancelled reservation for {bid}")
        return True, "Your reservation has been cancelled."


borrow_service = BorrowService()
