"""Circulation service: borrowing, returning, reserving and loan queries."""
from datetime import date, timedelta

from config.settings import LOAN_PERIOD_DAYS, MAX_BORROW_ADMIN, MAX_BORROW_USER
from services.auth_service import auth_service
from utils.database import DatabaseError, db_manager, fetch_one
from utils.logger import log_operation
from utils.validators import validator

UPSERT_BORROW_SQL = (
    "INSERT INTO user_book (StudentId, BookId, BorrowTime, ReturnTime, BorrowState, BookingState) "
    "VALUES (?, ?, ?, NULL, 1, 0) "
    "ON CONFLICT(StudentId, BookId) DO UPDATE SET "
    "BorrowTime = excluded.BorrowTime, ReturnTime = NULL, BorrowState = 1, BookingState = 0"
)
UPSERT_RESERVE_SQL = (
    "INSERT INTO user_book (StudentId, BookId, BorrowTime, ReturnTime, BorrowState, BookingState) "
    "VALUES (?, ?, ?, NULL, 0, ?) "
    "ON CONFLICT(StudentId, BookId) DO UPDATE SET "
    "BorrowTime = excluded.BorrowTime, ReturnTime = NULL, BorrowState = 0, "
    "BookingState = excluded.BookingState"
)


def _loan_status(borrow_time):
    """Return (due_date_str, overdue_flag_str) for a loan starting on borrow_time."""
    try:
        due = date.fromisoformat(str(borrow_time)) + timedelta(days=LOAN_PERIOD_DAYS)
    except ValueError:
        return "-", "-"
    return due.isoformat(), ("Yes" if date.today() > due else "No")


class BorrowService:
    def _check_access(self, student_id):
        current = auth_service.current_user
        if current is None:
            return False, "Authentication required: please log in first."
        ok, error = validator.validate_student_id(student_id)
        if not ok:
            return False, error
        if student_id != current["StudentId"] and not auth_service.is_admin():
            return False, "Permission denied: you can only manage your own circulation records."
        return True, ""

    def _check_request(self, student_id, book_id):
        ok, error = self._check_access(student_id)
        if not ok:
            return False, error
        return validator.validate_book_id(book_id)

    # ----- borrowing ------------------------------------------------------------
    def borrow_book(self, student_id, book_id):
        """Borrow a book. Returns (bool success, str message)."""
        ok, error = self._check_request(student_id, book_id)
        if not ok:
            return False, error
        today = date.today().isoformat()
        message = ""
        try:
            with db_manager.transaction() as cur:
                user = fetch_one(cur, "SELECT StudentId, IsAdmin FROM user WHERE StudentId = ?", (student_id,))
                if user is None:
                    return False, f"Student ID '{student_id}' does not exist."
                book = fetch_one(cur, "SELECT * FROM book WHERE BookId = ?", (book_id,))
                if book is None:
                    return False, f"Book ID '{book_id}' does not exist."
                title = book["BookName"]
                if book["NumCanBorrow"] <= 0:
                    return False, f"'{title}' is out of stock. You can reserve it to join the queue."
                record = fetch_one(cur, "SELECT * FROM user_book WHERE StudentId = ? AND BookId = ?",
                                   (student_id, book_id))
                if record is not None and record["BorrowState"] == 1:
                    return False, f"You have already borrowed '{title}'."
                is_reserved = record is not None and record["BookingState"] > 0
                if not is_reserved and book["NumCanBorrow"] - book["NumBookinged"] <= 0:
                    return False, (f"All available copies of '{title}' are reserved for the waiting queue. "
                                   "Please reserve it instead.")
                limit = MAX_BORROW_ADMIN if int(user["IsAdmin"] or 0) == 1 else MAX_BORROW_USER
                active = fetch_one(cur, "SELECT COUNT(*) AS c FROM user_book WHERE StudentId = ? AND BorrowState = 1",
                                   (student_id,))["c"]
                if active >= limit:
                    return False, f"Borrowing limit reached: at most {limit} books can be borrowed at a time."
                if is_reserved:
                    position = record["BookingState"]
                    cur.execute("UPDATE user_book SET BookingState = BookingState - 1 "
                                "WHERE BookId = ? AND BookingState > ?", (book_id, position))
                    cur.execute("UPDATE book SET NumBookinged = NumBookinged - 1 WHERE BookId = ?", (book_id,))
                cur.execute(UPSERT_BORROW_SQL, (student_id, book_id, today))
                cur.execute("UPDATE book SET NumCanBorrow = NumCanBorrow - 1 WHERE BookId = ?", (book_id,))
                due = (date.fromisoformat(today) + timedelta(days=LOAN_PERIOD_DAYS)).isoformat()
                message = (f"Borrow successful: '{title}' borrowed on {today}, "
                           f"due {due} ({LOAN_PERIOD_DAYS}-day loan period).")
        except DatabaseError:
            return False, "Borrowing failed because of a database error. Please try again."
        if message:
            log_operation("BOOK_BORROW", student_id, f"borrowed '{book_id}'")
            return True, message
        return False, "Borrowing was not completed."

    # ----- returning ------------------------------------------------------------
    def return_book(self, student_id, book_id):
        """Return a borrowed book. Returns (bool success, str message)."""
        ok, error = self._check_request(student_id, book_id)
        if not ok:
            return False, error
        today = date.today().isoformat()
        title = book_id
        next_student = None
        message = ""
        try:
            with db_manager.transaction() as cur:
                record = fetch_one(cur, "SELECT * FROM user_book WHERE StudentId = ? AND BookId = ?",
                                   (student_id, book_id))
                if record is None or record["BorrowState"] != 1:
                    return False, "No active loan of this book was found for this student ID."
                book = fetch_one(cur, "SELECT BookName FROM book WHERE BookId = ?", (book_id,))
                if book is not None:
                    title = book["BookName"]
                cur.execute("UPDATE user_book SET BorrowState = 0, ReturnTime = ?, BookingState = 0 "
                            "WHERE StudentId = ? AND BookId = ?", (today, student_id, book_id))
                cur.execute("UPDATE book SET NumCanBorrow = NumCanBorrow + 1 WHERE BookId = ?", (book_id,))
                head = fetch_one(cur, "SELECT StudentId FROM user_book WHERE BookId = ? AND BookingState > 0 "
                                      "ORDER BY BookingState LIMIT 1", (book_id,))
                if head is not None:
                    next_student = head["StudentId"]
                message = f"Return successful: '{title}' returned on {today}."
        except DatabaseError:
            return False, "Return failed because of a database error. Please try again."
        log_operation("BOOK_RETURN", student_id, f"returned '{book_id}'")
        if next_student is not None:
            message += f" Reservation notice: student {next_student} is first in the queue and has been notified."
            log_operation("RESERVATION_NOTIFY", next_student, f"copy of '{title}' is available for pickup")
        return True, message

    # ----- reservations ---------------------------------------------------------
    def reserve_book(self, student_id, book_id):
        """Join the reservation queue for an out-of-stock book. Returns (bool, str)."""
        ok, error = self._check_request(student_id, book_id)
        if not ok:
            return False, error
        today = date.today().isoformat()
        position = 0
        title = book_id
        try:
            with db_manager.transaction() as cur:
                user = fetch_one(cur, "SELECT StudentId FROM user WHERE StudentId = ?", (student_id,))
                if user is None:
                    return False, f"Student ID '{student_id}' does not exist."
                book = fetch_one(cur, "SELECT * FROM book WHERE BookId = ?", (book_id,))
                if book is None:
                    return False, f"Book ID '{book_id}' does not exist."
                title = book["BookName"]
                record = fetch_one(cur, "SELECT * FROM user_book WHERE StudentId = ? AND BookId = ?",
                                   (student_id, book_id))
                if record is not None and record["BorrowState"] == 1:
                    return False, f"You are currently borrowing '{title}'."
                if record is not None and record["BookingState"] > 0:
                    return False, f"You are already in the reservation queue (position {record['BookingState']})."
                if book["NumStorage"] == 0:
                    return False, f"'{title}' has no stock, so it cannot be reserved."
                if book["NumCanBorrow"] - book["NumBookinged"] > 0:
                    return False, f"'{title}' is currently available. Please borrow it instead of reserving."
                if book["NumBookinged"] >= book["NumStorage"]:
                    return False, f"The reservation queue for '{title}' is full."
                position = book["NumBookinged"] + 1
                cur.execute(UPSERT_RESERVE_SQL, (student_id, book_id, today, position))
                cur.execute("UPDATE book SET NumBookinged = NumBookinged + 1 WHERE BookId = ?", (book_id,))
        except DatabaseError:
            return False, "Reservation failed because of a database error. Please try again."
        log_operation("BOOK_RESERVE", student_id, f"reserved '{book_id}' at queue {position}")
        return True, f"Reservation successful for '{title}'. Your queue number is {position}."

    def cancel_reservation(self, student_id, book_id):
        ok, error = self._check_request(student_id, book_id)
        if not ok:
            return False, error
        try:
            with db_manager.transaction() as cur:
                record = fetch_one(cur, "SELECT * FROM user_book WHERE StudentId = ? AND BookId = ?",
                                   (student_id, book_id))
                if record is None or record["BookingState"] <= 0 or record["BorrowState"] == 1:
                    return False, "No reservation was found for this book and student ID."
                position = record["BookingState"]
                cur.execute("DELETE FROM user_book WHERE StudentId = ? AND BookId = ?", (student_id, book_id))
                cur.execute("UPDATE user_book SET BookingState = BookingState - 1 "
                            "WHERE BookId = ? AND BookingState > ?", (book_id, position))
                cur.execute("UPDATE book SET NumBookinged = NumBookinged - 1 WHERE BookId = ?", (book_id,))
        except DatabaseError:
            return False, "Cancellation failed because of a database error."
        log_operation("RESERVATION_CANCEL", student_id, f"cancelled reservation for '{book_id}'")
        return True, "Reservation cancelled. The queue has been updated."

    # ----- queries --------------------------------------------------------------
    def _fetch_records(self, where="", params=()):
        sql = ("SELECT ub.StudentId, ub.BookId, ub.BorrowTime, ub.ReturnTime, ub.BorrowState, "
               "ub.BookingState, b.BookName, b.Auth FROM user_book ub "
               "JOIN book b ON b.BookId = ub.BookId " + where +
               " ORDER BY ub.BorrowTime DESC, ub.BookId")
        try:
            return db_manager.execute_query(sql, params)
        except DatabaseError:
            return None

    @staticmethod
    def _categorize(rows):
        result = {"borrowed": [], "reserved": [], "history": []}
        for row in rows:
            due, overdue = _loan_status(row["BorrowTime"])
            if row["BorrowState"] == 1:
                row["DueDate"] = due
                row["Overdue"] = overdue
                result["borrowed"].append(row)
            elif row["BookingState"] > 0:
                result["reserved"].append(row)
            else:
                result["history"].append(row)
        return result

    def get_user_circulation(self, student_id):
        """Return {'borrowed': [...], 'reserved': [...], 'history': [...]} or None."""
        ok, _ = self._check_access(student_id)
        if not ok:
            return None
        rows = self._fetch_records("WHERE ub.StudentId = ?", (student_id,))
        if rows is None:
            return None
        return self._categorize(rows)

    def get_all_active_loans(self):
        rows = self._fetch_records("WHERE ub.BorrowState = 1")
        if rows is None:
            return []
        for row in rows:
            row["DueDate"], row["Overdue"] = _loan_status(row["BorrowTime"])
        return rows

    def get_book_status(self, book_id):
        """Return book details with loan and queue information, or None."""
        if not book_id:
            return None
        try:
            books = db_manager.execute_query("SELECT * FROM book WHERE BookId = ?", (book_id,))
            if not books:
                return None
            loans = db_manager.execute_query(
                "SELECT StudentId, BorrowTime FROM user_book WHERE BookId = ? AND BorrowState = 1 "
                "ORDER BY BorrowTime", (book_id,))
            queue = db_manager.execute_query(
                "SELECT StudentId, BookingState, BorrowTime FROM user_book "
                "WHERE BookId = ? AND BookingState > 0 ORDER BY BookingState", (book_id,))
        except DatabaseError:
            return None
        return {"book": books[0], "on_loan": len(loans), "loans": loans, "reservations": queue}


borrow_service = BorrowService()
