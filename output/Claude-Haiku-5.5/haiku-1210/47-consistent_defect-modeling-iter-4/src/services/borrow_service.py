"""Circulation service: borrowing, returning, reservation queue and circulation queries."""
import datetime

from config.settings import BUSINESS_RULES
from services.book_service import book_service
from utils.database import DatabaseError, db_manager
from utils.logger import log_error, log_operation
from utils.validators import validator

STOCK_MESSAGE_PREFIX = "Insufficient stock"


class _Rejected(Exception):
    """A business-rule rejection; raising it inside a transaction rolls it back."""


def _due_date(borrow_time_text):
    borrowed = datetime.date.fromisoformat(borrow_time_text)
    return borrowed + datetime.timedelta(days=BUSINESS_RULES["loan_period_days"])


class BorrowService:
    """Implements borrow, return and reservation business rules inside transactions."""

    @staticmethod
    def _validate_ids(student_id, book_id):
        ok, message = validator.validate_student_id(student_id)
        if not ok:
            return False, message
        return validator.validate_book_id(book_id)

    # ----- borrowing ---------------------------------------------------------
    def borrow_book(self, student_id, book_id):
        """Borrow one copy of a book. Returns (success, message)."""
        ok, message = self._validate_ids(student_id, book_id)
        if not ok:
            return False, message
        sid, bid = student_id.strip(), book_id.strip()
        today = datetime.date.today()
        today_text = today.isoformat()
        try:
            with db_manager.transaction() as conn:
                users = db_manager.tx_fetch(conn, "SELECT * FROM user WHERE StudentId = ?", (sid,))
                if not users:
                    raise _Rejected("Student ID not found. Please register before borrowing.")
                is_admin = int(users[0]["IsAdmin"] or 0) == 1
                limit = BUSINESS_RULES["max_borrow_admin"] if is_admin else BUSINESS_RULES["max_borrow_regular"]

                books = db_manager.tx_fetch(conn, "SELECT * FROM book WHERE BookId = ?", (bid,))
                if not books:
                    raise _Rejected("Book ID not found.")
                book = books[0]
                title = book["BookName"]

                max_copies = BUSINESS_RULES["max_copies_per_user"]
                copies = db_manager.tx_fetch(
                    conn,
                    "SELECT COUNT(*) AS c FROM user_book WHERE StudentId = ? AND BookId = ? AND BorrowState = 1",
                    (sid, bid),
                )[0]["c"]
                if int(copies) >= max_copies:
                    raise _Rejected(
                        f"This book has already been borrowed by the current user "
                        f"({copies} copies; the maximum is {max_copies} per book)."
                    )

                active = db_manager.tx_fetch(
                    conn,
                    "SELECT COUNT(*) AS c FROM user_book WHERE StudentId = ? AND BorrowState = 1",
                    (sid,),
                )[0]["c"]
                if int(active) >= limit:
                    raise _Rejected(
                        f"Borrowing limit reached: at most {limit} books can be borrowed at a time. "
                        "Please return a book first."
                    )

                can_borrow = int(book["NumCanBorrow"] or 0)
                booked = int(book["NumBookinged"] or 0)
                reservation = db_manager.tx_fetch(
                    conn,
                    "SELECT RecordId, BookingState FROM user_book WHERE StudentId = ? AND BookId = ? "
                    "AND BookingState > 0 ORDER BY BookingState LIMIT 1",
                    (sid, bid),
                )
                if reservation:
                    position = int(reservation[0]["BookingState"])
                    if can_borrow <= 0 or position > can_borrow:
                        raise _Rejected(
                            f"Insufficient stock: '{title}' is reserved for earlier users in the queue "
                            f"(your queue number: {position})."
                        )
                    db_manager.tx_execute(
                        conn,
                        "UPDATE user_book SET BorrowState = 1, BookingState = 0, BorrowTime = ?, "
                        "ReturnTime = NULL, UpdateTime = CURRENT_TIMESTAMP WHERE RecordId = ?",
                        (today_text, reservation[0]["RecordId"]),
                    )
                    db_manager.tx_execute(
                        conn,
                        "UPDATE user_book SET BookingState = BookingState - 1, UpdateTime = CURRENT_TIMESTAMP "
                        "WHERE BookId = ? AND BookingState > ?",
                        (bid, position),
                    )
                    db_manager.tx_execute(
                        conn,
                        "UPDATE book SET NumBookinged = NumBookinged - 1 WHERE BookId = ? AND NumBookinged > 0",
                        (bid,),
                    )
                else:
                    if can_borrow - booked <= 0:
                        raise _Rejected(
                            f"Insufficient stock: no copies of '{title}' are currently available. "
                            "You may reserve it instead."
                        )
                    db_manager.tx_execute(
                        conn,
                        "INSERT INTO user_book (StudentId, BookId, BorrowTime, BorrowState, BookingState, "
                        "CreateTime, UpdateTime) VALUES (?, ?, ?, 1, 0, CURRENT_TIMESTAMP, CURRENT_TIMESTAMP)",
                        (sid, bid, today_text),
                    )
                db_manager.tx_execute(
                    conn,
                    "UPDATE book SET NumStorage = NumStorage - 1, NumCanBorrow = NumCanBorrow - 1, "
                    "UpdateTime = CURRENT_TIMESTAMP WHERE BookId = ?",
                    (bid,),
                )
        except _Rejected as exc:
            return False, str(exc)
        except DatabaseError as exc:
            log_error("borrow_book", str(exc))
            return False, "Borrowing failed due to a system error. Please try again."
        due = today + datetime.timedelta(days=BUSINESS_RULES["loan_period_days"])
        log_operation("book_borrow", sid, f"book_id={bid}, borrow_time={today_text}, due={due.isoformat()}")
        return True, (
            f"Borrowing successful! '{title}' was borrowed on {today_text}. "
            f"Due date: {due.isoformat()}."
        )

    # ----- returning ---------------------------------------------------------
    def return_book(self, student_id, book_id):
        """Return one copy of a book. Returns (success, message)."""
        ok, message = self._validate_ids(student_id, book_id)
        if not ok:
            return False, message
        sid, bid = student_id.strip(), book_id.strip()
        today = datetime.date.today()
        try:
            with db_manager.transaction() as conn:
                records = db_manager.tx_fetch(
                    conn,
                    "SELECT RecordId, BorrowTime FROM user_book WHERE StudentId = ? AND BookId = ? "
                    "AND BorrowState = 1 ORDER BY BorrowTime, RecordId LIMIT 1",
                    (sid, bid),
                )
                if not records:
                    raise _Rejected("No active loan of this book was found for this student ID.")
                borrow_time = records[0]["BorrowTime"]
                db_manager.tx_execute(
                    conn,
                    "UPDATE user_book SET BorrowState = 0, ReturnTime = ?, UpdateTime = CURRENT_TIMESTAMP "
                    "WHERE RecordId = ?",
                    (today.isoformat(), records[0]["RecordId"]),
                )
                db_manager.tx_execute(
                    conn,
                    "UPDATE book SET NumStorage = NumStorage + 1, NumCanBorrow = NumCanBorrow + 1, "
                    "UpdateTime = CURRENT_TIMESTAMP WHERE BookId = ?",
                    (bid,),
                )
                titles = db_manager.tx_fetch(conn, "SELECT BookName FROM book WHERE BookId = ?", (bid,))
                next_rows = db_manager.tx_fetch(
                    conn,
                    "SELECT StudentId FROM user_book WHERE BookId = ? AND BookingState > 0 "
                    "ORDER BY BookingState LIMIT 1",
                    (bid,),
                )
        except _Rejected as exc:
            return False, str(exc)
        except DatabaseError as exc:
            log_error("return_book", str(exc))
            return False, "Return failed due to a system error. Please try again."

        title = titles[0]["BookName"] if titles else bid
        late_days = (today - _due_date(borrow_time)).days
        parts = [f"Return successful! '{title}' was returned on {today.isoformat()}."]
        if late_days > 0:
            parts.append(f"The book was returned {late_days} day(s) after the due date.")
        next_user = next_rows[0]["StudentId"] if next_rows else None
        if next_user:
            parts.append(f"Notice: user {next_user} is first in the reservation queue for this book.")
            log_operation("reservation_notify", next_user, f"book_id={bid} is available")
        log_operation("book_return", sid, f"book_id={bid}, return_time={today.isoformat()}")
        return True, " ".join(parts)

    # ----- reservations ------------------------------------------------------
    def reserve_book(self, student_id, book_id):
        """Place a reservation in the queue for a book without available copies.

        Returns (success, message); the message contains the queue number.
        """
        ok, message = self._validate_ids(student_id, book_id)
        if not ok:
            return False, message
        sid, bid = student_id.strip(), book_id.strip()
        today_text = datetime.date.today().isoformat()
        try:
            with db_manager.transaction() as conn:
                users = db_manager.tx_fetch(conn, "SELECT StudentId FROM user WHERE StudentId = ?", (sid,))
                if not users:
                    raise _Rejected("Student ID not found. Please register before reserving.")
                books = db_manager.tx_fetch(conn, "SELECT * FROM book WHERE BookId = ?", (bid,))
                if not books:
                    raise _Rejected("Book ID not found.")
                book = books[0]
                existing = db_manager.tx_fetch(
                    conn,
                    "SELECT BookingState FROM user_book WHERE StudentId = ? AND BookId = ? AND BookingState > 0",
                    (sid, bid),
                )
                if existing:
                    raise _Rejected(
                        f"You are already in the reservation queue for this book "
                        f"(queue number: {existing[0]['BookingState']})."
                    )
                can_borrow = int(book["NumCanBorrow"] or 0)
                booked = int(book["NumBookinged"] or 0)
                if can_borrow - booked > 0:
                    raise _Rejected("This book is currently available. Please borrow it directly.")
                on_loan = db_manager.tx_fetch(
                    conn,
                    "SELECT COUNT(*) AS c FROM user_book WHERE BookId = ? AND BorrowState = 1",
                    (bid,),
                )[0]["c"]
                total_copies = int(book["NumStorage"] or 0) + int(on_loan)
                if booked >= total_copies:
                    raise _Rejected("The reservation queue for this book is full.")
                max_queue = db_manager.tx_fetch(
                    conn,
                    "SELECT COALESCE(MAX(BookingState), 0) AS m FROM user_book WHERE BookId = ?",
                    (bid,),
                )[0]["m"]
                position = int(max_queue) + 1
                db_manager.tx_execute(
                    conn,
                    "INSERT INTO user_book (StudentId, BookId, BorrowTime, BorrowState, BookingState, "
                    "CreateTime, UpdateTime) VALUES (?, ?, ?, 0, ?, CURRENT_TIMESTAMP, CURRENT_TIMESTAMP)",
                    (sid, bid, today_text, position),
                )
                db_manager.tx_execute(
                    conn,
                    "UPDATE book SET NumBookinged = NumBookinged + 1, UpdateTime = CURRENT_TIMESTAMP WHERE BookId = ?",
                    (bid,),
                )
                title = book["BookName"]
        except _Rejected as exc:
            return False, str(exc)
        except DatabaseError as exc:
            log_error("reserve_book", str(exc))
            return False, "Reservation failed due to a system error. Please try again."
        log_operation("book_reserve", sid, f"book_id={bid}, queue_number={position}")
        return True, f"Reservation successful for '{title}'. Your queue number is {position}."

    def cancel_reservation(self, student_id, book_id):
        """Remove a user's place from the reservation queue. Returns (success, message)."""
        ok, message = self._validate_ids(student_id, book_id)
        if not ok:
            return False, message
        sid, bid = student_id.strip(), book_id.strip()
        try:
            with db_manager.transaction() as conn:
                rows = db_manager.tx_fetch(
                    conn,
                    "SELECT RecordId, BookingState FROM user_book WHERE StudentId = ? AND BookId = ? "
                    "AND BookingState > 0",
                    (sid, bid),
                )
                if not rows:
                    raise _Rejected("No reservation was found for this student ID and book.")
                position = int(rows[0]["BookingState"])
                db_manager.tx_execute(conn, "DELETE FROM user_book WHERE RecordId = ?", (rows[0]["RecordId"],))
                db_manager.tx_execute(
                    conn,
                    "UPDATE user_book SET BookingState = BookingState - 1, UpdateTime = CURRENT_TIMESTAMP "
                    "WHERE BookId = ? AND BookingState > ?",
                    (bid, position),
                )
                db_manager.tx_execute(
                    conn,
                    "UPDATE book SET NumBookinged = NumBookinged - 1 WHERE BookId = ? AND NumBookinged > 0",
                    (bid,),
                )
        except _Rejected as exc:
            return False, str(exc)
        except DatabaseError as exc:
            log_error("cancel_reservation", str(exc))
            return False, "Cancellation failed due to a system error. Please try again."
        log_operation("reservation_cancel", sid, f"book_id={bid}")
        return True, "Reservation cancelled."

    # ----- queries -----------------------------------------------------------
    def get_user_history(self, student_id):
        """Return {'current': [...], 'returned': [...], 'reservations': [...]} for a user."""
        result = {"current": [], "returned": [], "reservations": []}
        ok, _ = validator.validate_student_id(student_id)
        if not ok:
            return result
        try:
            rows = db_manager.execute_query(
                "SELECT ur.RecordId, ur.BookId, ur.BorrowTime, ur.ReturnTime, ur.BorrowState, ur.BookingState, "
                "b.BookName AS BookName FROM user_book ur LEFT JOIN book b ON b.BookId = ur.BookId "
                "WHERE ur.StudentId = ? ORDER BY ur.BorrowTime DESC, ur.RecordId DESC",
                (student_id.strip(),),
            )
        except DatabaseError:
            return result
        today = datetime.date.today()
        for row in rows:
            item = dict(row)
            item["BookName"] = row["BookName"] or "(deleted book)"
            if int(row["BorrowState"] or 0) == 1:
                due = _due_date(row["BorrowTime"])
                item["DueDate"] = due.isoformat()
                item["status"] = "OVERDUE" if today > due else "Borrowed"
                result["current"].append(item)
            elif int(row["BookingState"] or 0) > 0:
                item["status"] = f"Queue #{row['BookingState']}"
                result["reservations"].append(item)
            else:
                item["status"] = "Returned"
                result["returned"].append(item)
        return result

    def get_active_loans(self):
        try:
            return db_manager.execute_query(
                "SELECT ur.StudentId, ur.BookId, b.BookName AS BookName, ur.BorrowTime FROM user_book ur "
                "LEFT JOIN book b ON b.BookId = ur.BookId WHERE ur.BorrowState = 1 "
                "ORDER BY ur.BorrowTime, ur.RecordId"
            )
        except DatabaseError:
            return []

    def get_reservations(self):
        try:
            return db_manager.execute_query(
                "SELECT ur.StudentId, ur.BookId, b.BookName AS BookName, ur.BookingState, "
                "ur.BorrowTime AS RequestTime FROM user_book ur LEFT JOIN book b ON b.BookId = ur.BookId "
                "WHERE ur.BookingState > 0 ORDER BY ur.BookId, ur.BookingState"
            )
        except DatabaseError:
            return []

    def get_book_status(self, book_id):
        """Return {'book', 'loans', 'reservations'} for a book, or None when it does not exist."""
        ok, _ = validator.validate_book_id(book_id)
        if not ok:
            return None
        book = book_service.get_book_by_id(book_id)
        if book is None:
            return None
        try:
            loans = db_manager.execute_query(
                "SELECT StudentId, BorrowTime FROM user_book WHERE BookId = ? AND BorrowState = 1 "
                "ORDER BY BorrowTime, RecordId",
                (book.book_id,),
            )
            reservations = db_manager.execute_query(
                "SELECT StudentId, BookingState, BorrowTime AS RequestTime FROM user_book "
                "WHERE BookId = ? AND BookingState > 0 ORDER BY BookingState",
                (book.book_id,),
            )
        except DatabaseError:
            loans, reservations = [], []
        return {"book": book, "loans": loans, "reservations": reservations}


borrow_service = BorrowService()
