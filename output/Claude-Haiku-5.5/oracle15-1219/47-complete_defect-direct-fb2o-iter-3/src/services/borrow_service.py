"""Circulation: borrowing, returning, reserving and loan queries."""
from datetime import date, datetime, timedelta

from config.settings import DATE_FORMAT, LOAN_PERIOD_DAYS, MAX_BORROW_LIMIT
from services.auth_service import auth_service
from utils.database import db_manager
from utils.logger import log_error, log_operation
from utils.validators import validator


def today_string():
    return date.today().strftime(DATE_FORMAT)


def _due_date(borrow_time):
    try:
        start = datetime.strptime(str(borrow_time), DATE_FORMAT).date()
    except ValueError:
        return None
    return start + timedelta(days=LOAN_PERIOD_DAYS)


def _user_exists(conn, sid):
    return conn.execute("SELECT 1 FROM user WHERE StudentId = ?", (sid,)).fetchone() is not None


def _count_active_loans(conn, sid):
    row = conn.execute(
        "SELECT COUNT(*) AS c FROM user_book WHERE StudentId = ? AND BorrowState = 1", (sid,)
    ).fetchone()
    return int(row["c"])


def fulfill_reservations(conn, book_id):
    """Turn queued reservations into loans while copies are on the shelf.

    Must be called inside a transaction. Returns the list of student IDs served.
    """
    notified = []
    while True:
        book = conn.execute(
            "SELECT NumCanBorrow, NumBookinged FROM book WHERE BookId = ?", (book_id,)
        ).fetchone()
        if book is None or book["NumCanBorrow"] <= 0 or book["NumBookinged"] <= 0:
            break
        head = conn.execute(
            "SELECT RecordId, StudentId FROM user_book "
            "WHERE BookId = ? AND BorrowState = 0 AND BookingState > 0 "
            "ORDER BY BookingState ASC, RecordId ASC LIMIT 1",
            (book_id,),
        ).fetchone()
        if head is None:
            break
        conn.execute(
            "UPDATE user_book SET BorrowState = 1, BookingState = 0, BorrowTime = ?, "
            "ReturnTime = NULL, UpdateTime = CURRENT_TIMESTAMP WHERE RecordId = ?",
            (today_string(), head["RecordId"]),
        )
        conn.execute(
            "UPDATE book SET NumCanBorrow = NumCanBorrow - 1, NumBookinged = NumBookinged - 1, "
            "UpdateTime = CURRENT_TIMESTAMP WHERE BookId = ?",
            (book_id,),
        )
        notified.append(head["StudentId"])
    return notified


class BorrowService:
    """Business rules for loans, returns and reservations."""

    def _validate_ids(self, student_id, book_id):
        ok, msg = validator.validate_student_id(student_id)
        if not ok:
            return False, msg, None, None
        ok, msg = validator.validate_book_id(book_id)
        if not ok:
            return False, msg, None, None
        return True, "", student_id.strip(), str(book_id).strip()

    def borrow_book(self, student_id, book_id):
        ok, msg, sid, bid = self._validate_ids(student_id, book_id)
        if not ok:
            return False, msg

        current = auth_service.current_user
        if current is None:
            return False, "Authentication required: please log in before borrowing."
        if str(current.get("StudentId", "")).strip() != sid:
            return False, "Authentication failed: you are logged in as another student."

        try:
            with db_manager.transaction() as conn:
                if not _user_exists(conn, sid):
                    return False, "User not found. Please check your student ID."
                book = conn.execute(
                    "SELECT BookName, NumCanBorrow, NumBookinged FROM book WHERE BookId = ?", (bid,)
                ).fetchone()
                if book is None:
                    return False, "Book not found."
                title = book["BookName"]
                duplicate = conn.execute(
                    "SELECT 1 FROM user_book WHERE StudentId = ? AND BookId = ? AND BorrowState = 1",
                    (sid, bid),
                ).fetchone()
                if duplicate:
                    return False, f"You already borrowed '{title}'. Return it before borrowing again."
                if _count_active_loans(conn, sid) >= MAX_BORROW_LIMIT:
                    return False, (f"Borrowing limit reached: you may hold at most {MAX_BORROW_LIMIT} books. "
                                   f"Please return one first.")
                if book["NumCanBorrow"] <= 0:
                    return False, (f"Insufficient stock: no copies of '{title}' are available. "
                                   f"Use the reserve function to join the queue.")
                if book["NumCanBorrow"] <= book["NumBookinged"]:
                    return False, f"All available copies of '{title}' are reserved for queued users."

                conn.execute(
                    "INSERT INTO user_book (StudentId, BookId, BorrowTime, ReturnTime, BorrowState, BookingState) "
                    "VALUES (?, ?, ?, NULL, 1, 0)",
                    (sid, bid, today_string()),
                )
                conn.execute(
                    "UPDATE book SET NumCanBorrow = NumCanBorrow - 1, UpdateTime = CURRENT_TIMESTAMP "
                    "WHERE BookId = ?",
                    (bid,),
                )
                remaining = int(book["NumCanBorrow"]) - 1

            log_operation("borrow", sid, f"book={bid}")
            due = _due_date(today_string())
            return True, (f"Borrowing successful: '{title}'. Due date: {due.isoformat()}. "
                          f"Copies still available: {remaining}.")
        except Exception as exc:
            log_error("borrow", f"{sid} {bid}: {exc}")
            return False, "Borrowing failed due to a system error. Please try again."

    def return_book(self, student_id, book_id):
        ok, msg, sid, bid = self._validate_ids(student_id, book_id)
        if not ok:
            return False, msg
        try:
            with db_manager.transaction() as conn:
                loan = conn.execute(
                    "SELECT RecordId, BorrowTime FROM user_book "
                    "WHERE StudentId = ? AND BookId = ? AND BorrowState = 1 "
                    "ORDER BY BorrowTime, RecordId LIMIT 1",
                    (sid, bid),
                ).fetchone()
                if loan is None:
                    return False, "No active loan of this book was found for your account."
                book = conn.execute("SELECT BookName FROM book WHERE BookId = ?", (bid,)).fetchone()
                title = book["BookName"] if book else bid
                return_date = today_string()
                if return_date < str(loan["BorrowTime"]):
                    return False, "Return date must not be earlier than the borrow date."

                conn.execute(
                    "UPDATE user_book SET BorrowState = 0, ReturnTime = ?, UpdateTime = CURRENT_TIMESTAMP "
                    "WHERE RecordId = ?",
                    (return_date, loan["RecordId"]),
                )
                conn.execute(
                    "UPDATE book SET NumCanBorrow = NumCanBorrow + 1, UpdateTime = CURRENT_TIMESTAMP "
                    "WHERE BookId = ?",
                    (bid,),
                )
                notified = fulfill_reservations(conn, bid)

            log_operation("return", sid, f"book={bid}")
            message = f"Return successful: '{title}'. Return date: {return_date}."
            due = _due_date(loan["BorrowTime"])
            if due is not None and date.today() > due:
                message += " Note: the book was returned after the loan period (overdue)."
            for student in notified:
                message += f" Queue notice: a copy was assigned to student {student} from the reservation queue."
            return True, message
        except Exception as exc:
            log_error("return", f"{sid} {bid}: {exc}")
            return False, "Return failed due to a system error. Please try again."

    def reserve_book(self, student_id, book_id):
        ok, msg, sid, bid = self._validate_ids(student_id, book_id)
        if not ok:
            return False, msg
        try:
            with db_manager.transaction() as conn:
                if not _user_exists(conn, sid):
                    return False, "User not found. Please check your student ID."
                book = conn.execute(
                    "SELECT BookName, NumStorage, NumCanBorrow, NumBookinged FROM book WHERE BookId = ?",
                    (bid,),
                ).fetchone()
                if book is None:
                    return False, "Book not found."
                title = book["BookName"]
                if book["NumCanBorrow"] > book["NumBookinged"]:
                    return False, f"'{title}' is currently available. Please borrow it directly."
                if book["NumBookinged"] >= book["NumStorage"]:
                    return False, f"The reservation queue for '{title}' is full."
                if conn.execute(
                    "SELECT 1 FROM user_book WHERE StudentId = ? AND BookId = ? AND BorrowState = 0 AND BookingState > 0",
                    (sid, bid),
                ).fetchone():
                    return False, "You are already in the reservation queue for this book."
                if conn.execute(
                    "SELECT 1 FROM user_book WHERE StudentId = ? AND BookId = ? AND BorrowState = 1",
                    (sid, bid),
                ).fetchone():
                    return False, "You already have this book on loan."

                queue_no = int(conn.execute(
                    "SELECT COALESCE(MAX(BookingState), 0) + 1 AS q FROM user_book "
                    "WHERE BookId = ? AND BorrowState = 0 AND BookingState > 0",
                    (bid,),
                ).fetchone()["q"])
                conn.execute(
                    "INSERT INTO user_book (StudentId, BookId, BorrowTime, ReturnTime, BorrowState, BookingState) "
                    "VALUES (?, ?, ?, NULL, 0, ?)",
                    (sid, bid, today_string(), queue_no),
                )
                conn.execute(
                    "UPDATE book SET NumBookinged = NumBookinged + 1, UpdateTime = CURRENT_TIMESTAMP "
                    "WHERE BookId = ?",
                    (bid,),
                )
            log_operation("reserve", sid, f"book={bid} queue={queue_no}")
            return True, f"Reservation successful for '{title}'. Your queue number: {queue_no}."
        except Exception as exc:
            log_error("reserve", f"{sid} {bid}: {exc}")
            return False, "Reservation failed due to a system error. Please try again."

    def cancel_reservation(self, student_id, book_id):
        ok, msg, sid, bid = self._validate_ids(student_id, book_id)
        if not ok:
            return False, msg
        try:
            with db_manager.transaction() as conn:
                row = conn.execute(
                    "SELECT RecordId FROM user_book WHERE StudentId = ? AND BookId = ? "
                    "AND BorrowState = 0 AND BookingState > 0",
                    (sid, bid),
                ).fetchone()
                if row is None:
                    return False, "You are not in the reservation queue for this book."
                conn.execute("DELETE FROM user_book WHERE RecordId = ?", (row["RecordId"],))
                conn.execute(
                    "UPDATE book SET NumBookinged = NumBookinged - 1 WHERE BookId = ? AND NumBookinged > 0",
                    (bid,),
                )
            log_operation("cancel_reservation", sid, f"book={bid}")
            return True, "Reservation cancelled."
        except Exception as exc:
            log_error("cancel_reservation", f"{sid} {bid}: {exc}")
            return False, "Cancellation failed due to a system error."

    def get_user_history(self, student_id):
        """Return {'current': [...], 'reservations': [...], 'past': [...]}."""
        ok, _, sid, _ = self._validate_ids(student_id, "X")
        if not ok:
            return {"current": [], "reservations": [], "past": []}
        rows = db_manager.execute_query(
            "SELECT u.RecordId, u.BookId, b.BookName, u.BorrowTime, u.ReturnTime, "
            "u.BorrowState, u.BookingState "
            "FROM user_book u LEFT JOIN book b ON b.BookId = u.BookId "
            "WHERE u.StudentId = ? ORDER BY u.BorrowTime DESC, u.RecordId DESC",
            (sid,),
        )
        current, reservations, past = [], [], []
        for row in rows:
            if int(row["BorrowState"]) == 1:
                due = _due_date(row["BorrowTime"])
                row["DueDate"] = due.isoformat() if due else ""
                row["Overdue"] = "Yes" if due and date.today() > due else "No"
                current.append(row)
            elif int(row["BookingState"] or 0) > 0:
                reservations.append(row)
            else:
                past.append(row)
        return {"current": current, "reservations": reservations, "past": past}

    def list_active_loans(self):
        return db_manager.execute_query(
            "SELECT u.StudentId, u.BookId, b.BookName, u.BorrowTime FROM user_book u "
            "LEFT JOIN book b ON b.BookId = u.BookId WHERE u.BorrowState = 1 "
            "ORDER BY u.BorrowTime, u.StudentId"
        )

    def list_reservations(self, book_id=None):
        if book_id is not None and str(book_id).strip():
            return db_manager.execute_query(
                "SELECT u.StudentId, u.BookId, b.BookName, u.BookingState FROM user_book u "
                "LEFT JOIN book b ON b.BookId = u.BookId "
                "WHERE u.BookId = ? AND u.BorrowState = 0 AND u.BookingState > 0 ORDER BY u.BookingState",
                (str(book_id).strip(),),
            )
        return db_manager.execute_query(
            "SELECT u.StudentId, u.BookId, b.BookName, u.BookingState FROM user_book u "
            "LEFT JOIN book b ON b.BookId = u.BookId "
            "WHERE u.BorrowState = 0 AND u.BookingState > 0 ORDER BY u.BookId, u.BookingState"
        )

    def get_book_circulation(self, book_id):
        """Return {'book': row or None, 'loans': [...], 'queue': [...]}."""
        bid = str(book_id or "").strip()
        book_rows = db_manager.execute_query("SELECT * FROM book WHERE BookId = ?", (bid,))
        book = book_rows[0] if book_rows else None
        loans = db_manager.execute_query(
            "SELECT StudentId, BorrowTime FROM user_book WHERE BookId = ? AND BorrowState = 1 ORDER BY BorrowTime",
            (bid,),
        )
        queue = db_manager.execute_query(
            "SELECT StudentId, BookingState FROM user_book WHERE BookId = ? AND BorrowState = 0 "
            "AND BookingState > 0 ORDER BY BookingState",
            (bid,),
        )
        return {"book": book, "loans": loans, "queue": queue}


borrow_service = BorrowService()
