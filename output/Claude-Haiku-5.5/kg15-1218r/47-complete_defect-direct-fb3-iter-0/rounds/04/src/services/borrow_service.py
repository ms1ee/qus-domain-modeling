"""Circulation service: borrowing, returning, reservation queues and circulation records."""
from datetime import date

from config.settings import MAX_BORROW_LIMIT
from services.auth_service import auth_service
from services.book_service import book_service
from services.common import due_date_for, parse_date, today_str
from utils.database import db_manager, friendly_db_error
from utils.logger import log_operation
from utils.validators import validator


def _loan_view(row):
    """Add DueDate and Overdue fields to a loan row."""
    due = due_date_for(row["BorrowTime"])
    row["DueDate"] = due.isoformat()
    row["Overdue"] = "Yes" if date.today() > due else "No"
    return row


class BorrowService:
    """Business rules for loans, returns and reservations."""

    @staticmethod
    def _check_ids(student_id, book_id):
        ok, message = validator.validate_student_id(student_id)
        if not ok:
            return None, None, message
        ok, message = validator.validate_book_id(book_id)
        if not ok:
            return None, None, message
        return str(student_id).strip(), str(book_id).strip(), ""

    @staticmethod
    def _check_authentication(sid):
        """Borrowing requires a logged-in user acting on their own account (or an administrator)."""
        user = auth_service.current_user
        if user is None:
            return "You must be logged in to borrow books."
        if user["StudentId"] != sid and user["IsAdmin"] != 1:
            return "You can only borrow books for your own account."
        return ""

    @staticmethod
    def _find_reservation(sid, bid):
        rows = db_manager.execute_query(
            "SELECT RecordId, BookingState FROM user_book "
            "WHERE StudentId = ? AND BookId = ? AND BorrowState = 0 AND BookingState > 0",
            (sid, bid),
        )
        return rows[0] if rows else None

    @staticmethod
    def _has_active_loan(sid, bid):
        rows = db_manager.execute_query(
            "SELECT RecordId FROM user_book WHERE StudentId = ? AND BookId = ? AND BorrowState = 1",
            (sid, bid),
        )
        return bool(rows)

    @staticmethod
    def _count_active_loans(sid):
        return db_manager.execute_query(
            "SELECT COUNT(*) AS c FROM user_book WHERE StudentId = ? AND BorrowState = 1", (sid,)
        )[0]["c"]

    @staticmethod
    def _renumber_queue(bid, position):
        """Shift queue positions after the given position up by -1."""
        db_manager.execute_update(
            "UPDATE user_book SET BookingState = BookingState - 1, UpdateTime = CURRENT_TIMESTAMP "
            "WHERE BookId = ? AND BorrowState = 0 AND BookingState > ?",
            (bid, position),
        )

    def borrow_book(self, student_id, book_id):
        """Borrow a book, enforcing authentication, duplicate, stock, queue and borrowing limit rules. Returns (bool, str)."""
        sid, bid, error = self._check_ids(student_id, book_id)
        if error:
            return False, error
        error = self._check_authentication(sid)
        if error:
            return False, error
        today = today_str()
        try:
            with db_manager.transaction():
                if not db_manager.execute_query("SELECT StudentId FROM user WHERE StudentId = ?", (sid,)):
                    return False, "User not found. Please check your student ID."
                book = book_service.get_book_by_id(bid)
                if book is None:
                    return False, "Book not found. Please check the book ID."
                if self._has_active_loan(sid, bid):
                    return False, "You already have this book on loan. Return it before borrowing it again."
                if self._count_active_loans(sid) >= MAX_BORROW_LIMIT:
                    return False, (f"Borrowing limit reached: you can hold at most {MAX_BORROW_LIMIT} "
                                   "books at a time. Return a book first.")
                available = book["NumCanBorrow"]
                reservation = self._find_reservation(sid, bid)
                if reservation is not None:
                    position = reservation["BookingState"]
                    ahead = db_manager.execute_query(
                        "SELECT COUNT(*) AS c FROM user_book WHERE BookId = ? AND BorrowState = 0 "
                        "AND BookingState > 0 AND BookingState < ?",
                        (bid, position),
                    )[0]["c"]
                    if available <= 0 or ahead >= available:
                        return False, f"No copy is available for you yet. Your reservation is queue number {position}."
                    db_manager.execute_update(
                        "UPDATE user_book SET BorrowState = 1, BookingState = 0, BorrowTime = ?, "
                        "ReturnTime = NULL, UpdateTime = CURRENT_TIMESTAMP WHERE RecordId = ?",
                        (today, reservation["RecordId"]),
                    )
                    self._renumber_queue(bid, position)
                    db_manager.execute_update(
                        "UPDATE book SET NumBookinged = NumBookinged - 1, UpdateTime = CURRENT_TIMESTAMP "
                        "WHERE BookId = ? AND NumBookinged > 0",
                        (bid,),
                    )
                else:
                    if available <= 0:
                        return False, ("Insufficient stock: no copies are currently available. "
                                       "You can reserve this book to join the queue.")
                    if available <= book["NumBookinged"]:
                        return False, ("All available copies are held for users in the reservation queue. "
                                       "You can reserve this book to join the queue.")
                    db_manager.execute_update(
                        "INSERT INTO user_book (StudentId, BookId, BorrowTime, ReturnTime, BorrowState, BookingState) "
                        "VALUES (?, ?, ?, NULL, 1, 0)",
                        (sid, bid, today),
                    )
                db_manager.execute_update(
                    "UPDATE book SET NumCanBorrow = NumCanBorrow - 1, UpdateTime = CURRENT_TIMESTAMP WHERE BookId = ?",
                    (bid,),
                )
                due = due_date_for(today)
                title = book["BookName"]
        except Exception as exc:
            return False, friendly_db_error("borrow_book", exc)
        log_operation("BORROW", sid, f"book {bid} borrowed, due {due.isoformat()}")
        return True, f"Borrow successful: '{title}' ({bid}). Borrowed on {today}, due on {due.isoformat()}."

    def return_book(self, student_id, book_id):
        """Return a borrowed book, updating stock and the reservation queue. Returns (bool, str)."""
        sid, bid, error = self._check_ids(student_id, book_id)
        if error:
            return False, error
        today = today_str()
        today_d = parse_date(today)
        notify_user = None
        try:
            with db_manager.transaction():
                loans = db_manager.execute_query(
                    "SELECT RecordId, BorrowTime FROM user_book "
                    "WHERE StudentId = ? AND BookId = ? AND BorrowState = 1 ORDER BY RecordId LIMIT 1",
                    (sid, bid),
                )
                if not loans:
                    return False, "No active loan of this book was found for your student ID."
                loan = loans[0]
                book = book_service.get_book_by_id(bid)
                if book is None:
                    return False, "Book not found."
                db_manager.execute_update(
                    "UPDATE user_book SET BorrowState = 0, ReturnTime = ?, UpdateTime = CURRENT_TIMESTAMP "
                    "WHERE RecordId = ?",
                    (today, loan["RecordId"]),
                )
                db_manager.execute_update(
                    "UPDATE book SET NumCanBorrow = NumCanBorrow + 1, UpdateTime = CURRENT_TIMESTAMP WHERE BookId = ?",
                    (bid,),
                )
                due = due_date_for(loan["BorrowTime"])
                message = f"Return successful: '{book['BookName']}' ({bid}) returned on {today}."
                if today_d > due:
                    message += f" The book was {(today_d - due).days} day(s) overdue (due {due.isoformat()})."
                queue = db_manager.execute_query(
                    "SELECT StudentId, BookingState FROM user_book WHERE BookId = ? "
                    "AND BorrowState = 0 AND BookingState > 0 ORDER BY BookingState LIMIT 1",
                    (bid,),
                )
                if queue:
                    next_user = queue[0]
                    notify_user = next_user["StudentId"]
                    message += (f" Reservation notice: user {notify_user} (queue number "
                                f"{next_user['BookingState']}) has been notified that the book is available.")
        except Exception as exc:
            return False, friendly_db_error("return_book", exc)
        log_operation("RETURN", sid, f"book {bid} returned")
        if notify_user:
            log_operation("NOTIFY", notify_user, f"book {bid} available for reservation queue")
        return True, message

    def reserve_book(self, student_id, book_id):
        """Join the reservation queue for an out-of-stock book. Returns (bool, str)."""
        sid, bid, error = self._check_ids(student_id, book_id)
        if error:
            return False, error
        today = today_str()
        try:
            with db_manager.transaction():
                if not db_manager.execute_query("SELECT StudentId FROM user WHERE StudentId = ?", (sid,)):
                    return False, "User not found. Please check your student ID."
                book = book_service.get_book_by_id(bid)
                if book is None:
                    return False, "Book not found. Please check the book ID."
                if self._has_active_loan(sid, bid):
                    return False, "You already have this book on loan."
                existing = self._find_reservation(sid, bid)
                if existing is not None:
                    return False, (f"You are already in the reservation queue for this book "
                                   f"(queue number {existing['BookingState']}).")
                if book["NumCanBorrow"] > 0:
                    return False, "Copies are available now. Please borrow the book directly instead of reserving it."
                if book["NumBookinged"] >= book["NumStorage"]:
                    return False, "The reservation queue is full (reservations cannot exceed the stock quantity)."
                position = db_manager.execute_query(
                    "SELECT COALESCE(MAX(BookingState), 0) + 1 AS p FROM user_book "
                    "WHERE BookId = ? AND BorrowState = 0 AND BookingState > 0",
                    (bid,),
                )[0]["p"]
                db_manager.execute_update(
                    "INSERT INTO user_book (StudentId, BookId, BorrowTime, ReturnTime, BorrowState, BookingState) "
                    "VALUES (?, ?, ?, NULL, 0, ?)",
                    (sid, bid, today, position),
                )
                db_manager.execute_update(
                    "UPDATE book SET NumBookinged = NumBookinged + 1, UpdateTime = CURRENT_TIMESTAMP WHERE BookId = ?",
                    (bid,),
                )
                title = book["BookName"]
        except Exception as exc:
            return False, friendly_db_error("reserve_book", exc)
        log_operation("RESERVE", sid, f"book {bid} reserved, queue {position}")
        return True, f"Reservation successful for '{title}' ({bid}). Your queue number is {position}."

    def cancel_reservation(self, student_id, book_id):
        """Cancel a reservation and renumber the queue. Returns (bool, str)."""
        sid, bid, error = self._check_ids(student_id, book_id)
        if error:
            return False, error
        try:
            with db_manager.transaction():
                reservation = self._find_reservation(sid, bid)
                if reservation is None:
                    return False, "No reservation was found for this book."
                position = reservation["BookingState"]
                db_manager.execute_update("DELETE FROM user_book WHERE RecordId = ?", (reservation["RecordId"],))
                self._renumber_queue(bid, position)
                db_manager.execute_update(
                    "UPDATE book SET NumBookinged = NumBookinged - 1, UpdateTime = CURRENT_TIMESTAMP "
                    "WHERE BookId = ? AND NumBookinged > 0",
                    (bid,),
                )
        except Exception as exc:
            return False, friendly_db_error("cancel_reservation", exc)
        log_operation("CANCEL_RESERVATION", sid, f"book {bid} reservation cancelled")
        return True, "Your reservation has been cancelled."

    def get_user_records(self, student_id):
        """Return borrowed, reserved and historical records grouped by category."""
        sid = str(student_id or "").strip()
        rows = db_manager.execute_query(
            "SELECT ub.RecordId, ub.BookId, b.BookName, ub.BorrowTime, ub.ReturnTime, "
            "ub.BorrowState, ub.BookingState FROM user_book ub JOIN book b ON b.BookId = ub.BookId "
            "WHERE ub.StudentId = ? ORDER BY ub.BorrowTime DESC, ub.RecordId DESC",
            (sid,),
        )
        borrowed, reserved, history = [], [], []
        for row in rows:
            if row["BorrowState"] == 1:
                borrowed.append(_loan_view({
                    "BookId": row["BookId"], "BookName": row["BookName"], "BorrowTime": row["BorrowTime"],
                }))
            elif row["BookingState"] and row["BookingState"] > 0:
                reserved.append({
                    "BookId": row["BookId"], "BookName": row["BookName"], "QueueNumber": row["BookingState"],
                })
            else:
                history.append({
                    "BookId": row["BookId"], "BookName": row["BookName"],
                    "BorrowTime": row["BorrowTime"], "ReturnTime": row["ReturnTime"],
                })
        return {"borrowed": borrowed, "reserved": reserved, "history": history}

    def get_book_status(self, book_id):
        """Return book details with active loans and reservation queue, or None."""
        book = book_service.get_book_by_id(book_id)
        if book is None:
            return None
        bid = book["BookId"]
        loans = db_manager.execute_query(
            "SELECT ub.StudentId, u.Name, ub.BorrowTime FROM user_book ub "
            "LEFT JOIN user u ON u.StudentId = ub.StudentId "
            "WHERE ub.BookId = ? AND ub.BorrowState = 1 ORDER BY ub.BorrowTime",
            (bid,),
        )
        queue = db_manager.execute_query(
            "SELECT ub.BookingState AS QueueNumber, ub.StudentId, u.Name FROM user_book ub "
            "LEFT JOIN user u ON u.StudentId = ub.StudentId "
            "WHERE ub.BookId = ? AND ub.BorrowState = 0 AND ub.BookingState > 0 ORDER BY ub.BookingState",
            (bid,),
        )
        return {
            "book": book,
            "active_loans": [_loan_view(row) for row in loans],
            "reservations": queue,
        }

    def list_active_loans(self):
        """All active loans with due date and overdue flag."""
        rows = db_manager.execute_query(
            "SELECT ub.StudentId, ub.BookId, b.BookName, ub.BorrowTime FROM user_book ub "
            "JOIN book b ON b.BookId = ub.BookId WHERE ub.BorrowState = 1 ORDER BY ub.BorrowTime, ub.RecordId"
        )
        return [_loan_view(row) for row in rows]

    def list_reservations(self):
        """All pending reservations ordered by book and queue position."""
        return db_manager.execute_query(
            "SELECT ub.BookId, b.BookName, ub.BookingState AS QueueNumber, ub.StudentId "
            "FROM user_book ub JOIN book b ON b.BookId = ub.BookId "
            "WHERE ub.BorrowState = 0 AND ub.BookingState > 0 ORDER BY ub.BookId, ub.BookingState"
        )


borrow_service = BorrowService()
