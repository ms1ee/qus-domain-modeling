"""Circulation service: borrowing, returning and reservation queue."""

from datetime import date, datetime, timedelta

from config.settings import DATE_FORMAT, LOAN_LIMITS, LOAN_PERIOD_DAYS
from services.auth_service import auth_service
from services.errors import BusinessError
from utils.database import DatabaseError, db_manager
from utils.logger import log_operation

SELECT_RECORD_SQL = "SELECT * FROM user_book WHERE StudentId = ? AND BookId = ?"


def today_str() -> str:
    return date.today().strftime(DATE_FORMAT)


def parse_date(value):
    if not value:
        return None
    try:
        return datetime.strptime(str(value)[:10], DATE_FORMAT).date()
    except ValueError:
        return None


def is_overdue(borrow_time, return_time=None) -> bool:
    """A loan is overdue when it is still open and older than the loan period."""
    if return_time:
        return False
    start = parse_date(borrow_time)
    return start is not None and (date.today() - start).days > LOAN_PERIOD_DAYS


def due_date_str(borrow_time) -> str:
    start = parse_date(borrow_time)
    if start is None:
        return "-"
    return (start + timedelta(days=LOAN_PERIOD_DAYS)).strftime(DATE_FORMAT)


class BorrowService:
    """Borrow, return and reserve books. Each change runs inside a transaction."""

    @staticmethod
    def _require_session(student_id):
        user = auth_service.current_user
        if user is None:
            return False, "You must log in before using circulation services."
        if user.student_id != student_id:
            return False, "You can only perform circulation operations on your own account."
        return True, ""

    def borrow_book(self, student_id, book_id):
        """Borrow a book. Returns (success, message)."""
        ok, msg = self._require_session(student_id)
        if not ok:
            return False, msg
        bid = "" if book_id is None else str(book_id).strip()
        if not bid:
            return False, "Book ID cannot be empty."
        try:
            with db_manager.transaction() as conn:
                user_row = conn.execute(
                    "SELECT IsAdmin FROM user WHERE StudentId = ?", (student_id,)
                ).fetchone()
                if user_row is None:
                    raise BusinessError("User account not found.")
                book = conn.execute("SELECT * FROM book WHERE BookId = ?", (bid,)).fetchone()
                if book is None:
                    raise BusinessError("Book not found.")
                record = conn.execute(SELECT_RECORD_SQL, (student_id, bid)).fetchone()
                if record is not None and int(record["BorrowState"] or 0) == 1:
                    raise BusinessError("You have already borrowed this book.")
                reserved_pos = 0
                if record is not None and int(record["BookingState"] or 0) > 0:
                    reserved_pos = int(record["BookingState"])

                role = "admin" if int(user_row["IsAdmin"] or 0) == 1 else "user"
                limit = LOAN_LIMITS[role]
                loan_count = conn.execute(
                    "SELECT COUNT(*) AS c FROM user_book WHERE StudentId = ? AND BorrowState = 1",
                    (student_id,),
                ).fetchone()["c"]
                if loan_count >= limit:
                    raise BusinessError(
                        f"Borrowing limit reached ({limit} books for your account type). "
                        "Return a book before borrowing another."
                    )

                available = int(book["NumCanBorrow"] or 0)
                if available <= 0:
                    raise BusinessError("This book is out of stock. You can reserve it instead.")
                booked = int(book["NumBookinged"] or 0)
                ahead = reserved_pos - 1 if reserved_pos > 0 else booked
                if available <= ahead:
                    raise BusinessError("All available copies are reserved for users ahead in the queue.")

                now = today_str()
                if record is None:
                    conn.execute(
                        "INSERT INTO user_book (StudentId, BookId, BorrowTime, ReturnTime, BorrowState, BookingState) "
                        "VALUES (?, ?, ?, NULL, 1, 0)",
                        (student_id, bid, now),
                    )
                else:
                    conn.execute(
                        "UPDATE user_book SET BorrowTime = ?, ReturnTime = NULL, BorrowState = 1, "
                        "BookingState = 0, UpdateTime = CURRENT_TIMESTAMP "
                        "WHERE StudentId = ? AND BookId = ?",
                        (now, student_id, bid),
                    )
                new_booked = booked
                if reserved_pos > 0:
                    conn.execute(
                        "UPDATE user_book SET BookingState = BookingState - 1, UpdateTime = CURRENT_TIMESTAMP "
                        "WHERE BookId = ? AND BookingState > ?",
                        (bid, reserved_pos),
                    )
                    new_booked = max(0, booked - 1)
                conn.execute(
                    "UPDATE book SET NumCanBorrow = NumCanBorrow - 1, NumBookinged = ?, "
                    "UpdateTime = CURRENT_TIMESTAMP WHERE BookId = ?",
                    (new_booked, bid),
                )
                title = book["BookName"]
        except BusinessError as exc:
            return False, str(exc)
        except DatabaseError:
            return False, "Borrowing failed because of a database error. No changes were made."
        due = (date.today() + timedelta(days=LOAN_PERIOD_DAYS)).strftime(DATE_FORMAT)
        log_operation("BORROW", student_id, f"book {bid} borrowed")
        return True, f"Borrowed '{title}' (ID {bid}) successfully. Please return it by {due}."

    def return_book(self, student_id, book_id):
        """Return a borrowed book and hand the copy to the next reservation in the queue."""
        ok, msg = self._require_session(student_id)
        if not ok:
            return False, msg
        bid = "" if book_id is None else str(book_id).strip()
        if not bid:
            return False, "Book ID cannot be empty."
        try:
            with db_manager.transaction() as conn:
                record = conn.execute(SELECT_RECORD_SQL, (student_id, bid)).fetchone()
                if record is None or int(record["BorrowState"] or 0) != 1:
                    raise BusinessError("You have not borrowed this book, so it cannot be returned.")
                book = conn.execute("SELECT * FROM book WHERE BookId = ?", (bid,)).fetchone()
                if book is None:
                    raise BusinessError("Book record not found.")
                borrow_time = record["BorrowTime"]
                now = today_str()
                conn.execute(
                    "UPDATE user_book SET BorrowState = 0, ReturnTime = ?, UpdateTime = CURRENT_TIMESTAMP "
                    "WHERE StudentId = ? AND BookId = ?",
                    (now, student_id, bid),
                )
                available = min(int(book["NumCanBorrow"] or 0) + 1, int(book["NumStorage"] or 0))
                conn.execute(
                    "UPDATE book SET NumCanBorrow = ?, UpdateTime = CURRENT_TIMESTAMP WHERE BookId = ?",
                    (available, bid),
                )
                next_row = conn.execute(
                    "SELECT StudentId FROM user_book WHERE BookId = ? AND BorrowState = 0 "
                    "AND BookingState > 0 ORDER BY BookingState LIMIT 1",
                    (bid,),
                ).fetchone()
                waiting = next_row["StudentId"] if next_row else None
                title = book["BookName"]
        except BusinessError as exc:
            return False, str(exc)
        except DatabaseError:
            return False, "Return failed because of a database error. No changes were made."
        message = f"Returned '{title}' (ID {bid}) successfully."
        start = parse_date(borrow_time)
        if start is not None and (date.today() - start).days > LOAN_PERIOD_DAYS:
            message += f" Note: the book was returned overdue ({(date.today() - start).days} days)."
        if waiting:
            message += f" The next reservation in the queue is student {waiting}."
            log_operation("QUEUE_NOTIFY", waiting, f"book {bid} is available for pickup")
        log_operation("RETURN", student_id, f"book {bid} returned")
        return True, message

    def reserve_book(self, student_id, book_id):
        """Join the reservation queue for a book with no free copies. Returns (success, message)."""
        ok, msg = self._require_session(student_id)
        if not ok:
            return False, msg
        bid = "" if book_id is None else str(book_id).strip()
        if not bid:
            return False, "Book ID cannot be empty."
        try:
            with db_manager.transaction() as conn:
                book = conn.execute("SELECT * FROM book WHERE BookId = ?", (bid,)).fetchone()
                if book is None:
                    raise BusinessError("Book not found.")
                record = conn.execute(SELECT_RECORD_SQL, (student_id, bid)).fetchone()
                if record is not None and int(record["BorrowState"] or 0) == 1:
                    raise BusinessError("You currently have this book on loan.")
                if record is not None and int(record["BookingState"] or 0) > 0:
                    raise BusinessError(
                        f"You are already in the reservation queue (position {record['BookingState']})."
                    )
                stock = int(book["NumStorage"] or 0)
                if stock <= 0:
                    raise BusinessError("This book has no stock, so it cannot be reserved.")
                booked = int(book["NumBookinged"] or 0)
                if int(book["NumCanBorrow"] or 0) > booked:
                    raise BusinessError("Copies are currently available. Please borrow the book directly.")
                if booked >= stock:
                    raise BusinessError(f"The reservation queue is full (maximum {stock}).")
                position = booked + 1
                now = today_str()
                if record is None:
                    conn.execute(
                        "INSERT INTO user_book (StudentId, BookId, BorrowTime, ReturnTime, BorrowState, BookingState) "
                        "VALUES (?, ?, ?, NULL, 0, ?)",
                        (student_id, bid, now, position),
                    )
                else:
                    conn.execute(
                        "UPDATE user_book SET BorrowTime = ?, ReturnTime = NULL, BorrowState = 0, "
                        "BookingState = ?, UpdateTime = CURRENT_TIMESTAMP WHERE StudentId = ? AND BookId = ?",
                        (now, position, student_id, bid),
                    )
                conn.execute(
                    "UPDATE book SET NumBookinged = ?, UpdateTime = CURRENT_TIMESTAMP WHERE BookId = ?",
                    (booked + 1, bid),
                )
                title = book["BookName"]
        except BusinessError as exc:
            return False, str(exc)
        except DatabaseError:
            return False, "Reservation failed because of a database error. No changes were made."
        log_operation("RESERVE", student_id, f"book {bid} reserved at queue {position}")
        return True, f"Reservation successful for '{title}'. Your queue number is {position}."

    def cancel_reservation(self, student_id, book_id):
        """Remove the user from the reservation queue and renumber the queue."""
        ok, msg = self._require_session(student_id)
        if not ok:
            return False, msg
        bid = "" if book_id is None else str(book_id).strip()
        try:
            with db_manager.transaction() as conn:
                record = conn.execute(SELECT_RECORD_SQL, (student_id, bid)).fetchone()
                if record is None or int(record["BookingState"] or 0) <= 0 or int(record["BorrowState"] or 0) == 1:
                    raise BusinessError("You do not have a reservation for this book.")
                position = int(record["BookingState"])
                conn.execute(
                    "DELETE FROM user_book WHERE StudentId = ? AND BookId = ?",
                    (student_id, bid),
                )
                conn.execute(
                    "UPDATE user_book SET BookingState = BookingState - 1, UpdateTime = CURRENT_TIMESTAMP "
                    "WHERE BookId = ? AND BookingState > ?",
                    (bid, position),
                )
                book = conn.execute("SELECT NumBookinged FROM book WHERE BookId = ?", (bid,)).fetchone()
                booked = max(0, int(book["NumBookinged"] or 0) - 1) if book else 0
                conn.execute(
                    "UPDATE book SET NumBookinged = ?, UpdateTime = CURRENT_TIMESTAMP WHERE BookId = ?",
                    (booked, bid),
                )
        except BusinessError as exc:
            return False, str(exc)
        except DatabaseError:
            return False, "Cancellation failed because of a database error."
        log_operation("CANCEL_RESERVATION", student_id, f"book {bid} reservation cancelled")
        return True, "Your reservation has been cancelled."

    def get_user_records(self, student_id) -> dict:
        """Return {'borrowed': [...], 'reserved': [...], 'returned': [...]} for the user."""
        result = {"borrowed": [], "reserved": [], "returned": []}
        rows = db_manager.execute_query(
            """
            SELECT ub.StudentId, ub.BookId, ub.BorrowTime, ub.ReturnTime,
                   ub.BorrowState, ub.BookingState, b.BookName, b.Auth
            FROM user_book ub JOIN book b ON b.BookId = ub.BookId
            WHERE ub.StudentId = ?
            ORDER BY ub.BorrowTime DESC, ub.BookId
            """,
            (student_id,),
        )
        for row in rows:
            item = dict(row)
            item["DueDate"] = due_date_str(row["BorrowTime"])
            item["Overdue"] = "Yes" if is_overdue(row["BorrowTime"], row["ReturnTime"]) else "No"
            if int(row["BorrowState"] or 0) == 1:
                result["borrowed"].append(item)
            elif int(row["BookingState"] or 0) > 0:
                result["reserved"].append(item)
            else:
                result["returned"].append(item)
        return result


borrow_service = BorrowService()
