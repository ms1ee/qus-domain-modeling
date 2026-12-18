"""Circulation service: borrowing, returning, reservations and queue handling."""
from datetime import date, timedelta

from config.settings import BUSINESS_RULES
from models.entities import parse_date
from services.auth_service import auth_service
from services.errors import BusinessRuleError
from utils.database import db_manager, DatabaseError
from utils.logger import log_operation
from utils.validators import validator, clean_text


class BorrowService:
    """Implements borrowing, returning and reservation rules."""

    # ----- helpers ------------------------------------------------------------------
    def _verify_identity(self, student_id):
        user = auth_service.current_user
        if user is None:
            return "Authentication required: please log in before borrowing or reserving books."
        if not student_id or user.studentId != student_id:
            return "You can only manage circulation for your own account."
        return None

    @staticmethod
    def _fetch_record(conn, student_id, book_id):
        return conn.execute(
            "SELECT StudentId, BookId, BorrowTime, ReturnTime, BorrowState, BookingState "
            "FROM user_book WHERE StudentId = ? AND BookId = ?",
            (student_id, book_id),
        ).fetchone()

    @staticmethod
    def _count_active_loans(conn, student_id):
        row = conn.execute(
            "SELECT COUNT(*) AS n FROM user_book WHERE StudentId = ? AND BorrowState = 1",
            (student_id,)).fetchone()
        return int(row["n"] or 0)

    @staticmethod
    def _loan_limit(is_admin):
        if is_admin:
            return BUSINESS_RULES["borrow_limit_admin"]
        return BUSINESS_RULES["borrow_limit_user"]

    @staticmethod
    def _today():
        return date.today().isoformat()

    def _fulfil_next_reservation(self, conn, book_id, today):
        """Assign a returned copy to the first person in the reservation queue."""
        book = conn.execute("SELECT NumCanBorrow FROM book WHERE BookId = ?",
                            (book_id,)).fetchone()
        if book is None or int(book["NumCanBorrow"] or 0) <= 0:
            return None
        nxt = conn.execute(
            "SELECT StudentId FROM user_book WHERE BookId = ? AND BookingState > 0 "
            "ORDER BY BookingState ASC LIMIT 1", (book_id,)).fetchone()
        if nxt is None:
            return None
        reader = nxt["StudentId"]
        conn.execute(
            "UPDATE user_book SET BorrowState = 1, BookingState = 0, BorrowTime = ?, "
            "ReturnTime = NULL, UpdateTime = CURRENT_TIMESTAMP WHERE StudentId = ? AND BookId = ?",
            (today, reader, book_id))
        conn.execute(
            "UPDATE book SET NumCanBorrow = NumCanBorrow - 1, "
            "NumBookinged = MAX(NumBookinged - 1, 0), UpdateTime = CURRENT_TIMESTAMP "
            "WHERE BookId = ?", (book_id,))
        conn.execute(
            "UPDATE user_book SET BookingState = BookingState - 1 "
            "WHERE BookId = ? AND BookingState > 0", (book_id,))
        log_operation("RESERVATION_FULFILLED", reader,
                      f"book {book_id} assigned to the next reader in the queue")
        return reader

    @staticmethod
    def _decorate_loan(row):
        borrow_date = parse_date(row["borrow_time"])
        due = borrow_date + timedelta(days=BUSINESS_RULES["loan_period_days"]) if borrow_date else None
        item = dict(row)
        item["borrow_time"] = str(row["borrow_time"])[:10]
        item["due_date"] = due.isoformat() if due else "-"
        item["status"] = "Overdue" if due and date.today() > due else "Borrowed"
        return item

    # ----- borrowing ----------------------------------------------------------------
    def borrow_book(self, student_id, book_id):
        student_id = clean_text(student_id)
        book_id = clean_text(book_id)
        error = self._verify_identity(student_id)
        if error:
            return False, error
        ok, message = validator.validate_book_id(book_id)
        if not ok:
            return False, message
        today = self._today()
        title = book_id
        try:
            with db_manager.transaction() as conn:
                user_row = conn.execute("SELECT IsAdmin FROM user WHERE StudentId = ?",
                                        (student_id,)).fetchone()
                if user_row is None:
                    raise BusinessRuleError("Your user account could not be found.")
                book = conn.execute("SELECT BookName, NumCanBorrow FROM book WHERE BookId = ?",
                                    (book_id,)).fetchone()
                if book is None:
                    raise BusinessRuleError(f"Book '{book_id}' does not exist.")
                title = book["BookName"]
                record = self._fetch_record(conn, student_id, book_id)
                if record is not None and int(record["BorrowState"] or 0) == 1:
                    raise BusinessRuleError(
                        f"You have already borrowed '{title}'. Duplicate borrowing is not allowed.")
                if record is not None and int(record["BookingState"] or 0) > 0:
                    raise BusinessRuleError(
                        f"You already have a reservation for '{title}' "
                        f"(queue number {record['BookingState']}).")
                if int(book["NumCanBorrow"] or 0) <= 0:
                    raise BusinessRuleError(
                        f"'{title}' is out of stock. You can reserve it to join the waiting queue.")
                limit = self._loan_limit(int(user_row["IsAdmin"] or 0) == 1)
                if self._count_active_loans(conn, student_id) >= limit:
                    raise BusinessRuleError(
                        f"Borrowing limit reached: at most {limit} books can be borrowed at once. "
                        "Please return a book first.")
                if record is not None:
                    conn.execute(
                        "UPDATE user_book SET BorrowTime = ?, ReturnTime = NULL, BorrowState = 1, "
                        "BookingState = 0, UpdateTime = CURRENT_TIMESTAMP "
                        "WHERE StudentId = ? AND BookId = ?", (today, student_id, book_id))
                else:
                    conn.execute(
                        "INSERT INTO user_book (StudentId, BookId, BorrowTime, ReturnTime, "
                        "BorrowState, BookingState) VALUES (?, ?, ?, NULL, 1, 0)",
                        (student_id, book_id, today))
                conn.execute(
                    "UPDATE book SET NumCanBorrow = NumCanBorrow - 1, "
                    "UpdateTime = CURRENT_TIMESTAMP WHERE BookId = ?", (book_id,))
        except (BusinessRuleError, DatabaseError) as exc:
            return False, str(exc)
        due = date.today() + timedelta(days=BUSINESS_RULES["loan_period_days"])
        log_operation("BORROW", student_id, f"borrowed book {book_id}; due {due.isoformat()}")
        return True, (f"Borrowing successful! '{title}' was borrowed on {today}. "
                      f"Due date: {due.isoformat()}.")

    def return_book(self, student_id, book_id):
        student_id = clean_text(student_id)
        book_id = clean_text(book_id)
        user = auth_service.current_user
        if user is not None and not user.is_admin and user.studentId != student_id:
            return False, "You can only return books borrowed under your own account."
        ok, message = validator.validate_book_id(book_id)
        if not ok:
            return False, message
        today = self._today()
        title = book_id
        next_reader = None
        try:
            with db_manager.transaction() as conn:
                record = self._fetch_record(conn, student_id, book_id)
                if record is None or int(record["BorrowState"] or 0) != 1:
                    raise BusinessRuleError("This book is not currently borrowed under this account.")
                book = conn.execute("SELECT BookName FROM book WHERE BookId = ?",
                                    (book_id,)).fetchone()
                if book is None:
                    raise BusinessRuleError("Book not found.")
                title = book["BookName"]
                conn.execute(
                    "UPDATE user_book SET BorrowState = 0, ReturnTime = ?, "
                    "UpdateTime = CURRENT_TIMESTAMP WHERE StudentId = ? AND BookId = ?",
                    (today, student_id, book_id))
                conn.execute(
                    "UPDATE book SET NumCanBorrow = MIN(NumStorage, NumCanBorrow + 1), "
                    "UpdateTime = CURRENT_TIMESTAMP WHERE BookId = ?", (book_id,))
                next_reader = self._fulfil_next_reservation(conn, book_id, today)
        except (BusinessRuleError, DatabaseError) as exc:
            return False, str(exc)
        message = f"Return successful! '{title}' has been returned on {today}."
        if next_reader:
            message += f" The book has been passed to the next reader in the queue ({next_reader})."
        log_operation("RETURN", student_id, f"returned book {book_id}")
        return True, message

    # ----- reservations -------------------------------------------------------------
    def reserve_book(self, student_id, book_id):
        student_id = clean_text(student_id)
        book_id = clean_text(book_id)
        error = self._verify_identity(student_id)
        if error:
            return False, error
        ok, message = validator.validate_book_id(book_id)
        if not ok:
            return False, message
        today = self._today()
        title = book_id
        queue_number = 0
        try:
            with db_manager.transaction() as conn:
                user_row = conn.execute("SELECT StudentId FROM user WHERE StudentId = ?",
                                        (student_id,)).fetchone()
                if user_row is None:
                    raise BusinessRuleError("Your user account could not be found.")
                book = conn.execute(
                    "SELECT BookName, NumStorage, NumCanBorrow, NumBookinged FROM book "
                    "WHERE BookId = ?", (book_id,)).fetchone()
                if book is None:
                    raise BusinessRuleError(f"Book '{book_id}' does not exist.")
                title = book["BookName"]
                record = self._fetch_record(conn, student_id, book_id)
                if record is not None and int(record["BorrowState"] or 0) == 1:
                    raise BusinessRuleError(f"You have already borrowed '{title}'.")
                if record is not None and int(record["BookingState"] or 0) > 0:
                    raise BusinessRuleError(
                        f"You are already in the reservation queue for '{title}' "
                        f"(queue number {record['BookingState']}).")
                if int(book["NumCanBorrow"] or 0) > 0:
                    raise BusinessRuleError(
                        f"'{title}' is currently available. Please borrow it instead of reserving.")
                if int(book["NumBookinged"] or 0) >= int(book["NumStorage"] or 0):
                    raise BusinessRuleError("The reservation queue for this book is full.")
                queue_number = int(conn.execute(
                    "SELECT COALESCE(MAX(BookingState), 0) AS m FROM user_book "
                    "WHERE BookId = ? AND BookingState > 0", (book_id,)).fetchone()["m"]) + 1
                if record is not None:
                    conn.execute(
                        "UPDATE user_book SET BorrowTime = ?, ReturnTime = NULL, BorrowState = 0, "
                        "BookingState = ?, UpdateTime = CURRENT_TIMESTAMP "
                        "WHERE StudentId = ? AND BookId = ?",
                        (today, queue_number, student_id, book_id))
                else:
                    conn.execute(
                        "INSERT INTO user_book (StudentId, BookId, BorrowTime, ReturnTime, "
                        "BorrowState, BookingState) VALUES (?, ?, ?, NULL, 0, ?)",
                        (student_id, book_id, today, queue_number))
                conn.execute(
                    "UPDATE book SET NumBookinged = NumBookinged + 1, "
                    "UpdateTime = CURRENT_TIMESTAMP WHERE BookId = ?", (book_id,))
        except (BusinessRuleError, DatabaseError) as exc:
            return False, str(exc)
        log_operation("RESERVE", student_id, f"reserved book {book_id}; queue {queue_number}")
        return True, (f"Reservation successful for '{title}'. "
                      f"Your queue number is {queue_number}.")

    def cancel_reservation(self, student_id, book_id):
        student_id = clean_text(student_id)
        book_id = clean_text(book_id)
        error = self._verify_identity(student_id)
        if error:
            return False, error
        try:
            with db_manager.transaction() as conn:
                record = self._fetch_record(conn, student_id, book_id)
                if record is None or int(record["BookingState"] or 0) <= 0:
                    raise BusinessRuleError("You have no active reservation for this book.")
                old_position = int(record["BookingState"])
                conn.execute("DELETE FROM user_book WHERE StudentId = ? AND BookId = ?",
                             (student_id, book_id))
                conn.execute(
                    "UPDATE book SET NumBookinged = MAX(NumBookinged - 1, 0), "
                    "UpdateTime = CURRENT_TIMESTAMP WHERE BookId = ?", (book_id,))
                conn.execute(
                    "UPDATE user_book SET BookingState = BookingState - 1 "
                    "WHERE BookId = ? AND BookingState > ?", (book_id, old_position))
        except (BusinessRuleError, DatabaseError) as exc:
            return False, str(exc)
        log_operation("CANCEL_RESERVATION", student_id, f"cancelled reservation for {book_id}")
        return True, "Your reservation has been cancelled."

    # ----- queries ------------------------------------------------------------------
    def get_active_loans(self, student_id):
        rows = db_manager.execute_query(
            "SELECT ub.BookId AS book_id, b.BookName AS title, ub.BorrowTime AS borrow_time "
            "FROM user_book ub JOIN book b ON b.BookId = ub.BookId "
            "WHERE ub.StudentId = ? AND ub.BorrowState = 1 ORDER BY ub.BorrowTime",
            (clean_text(student_id),))
        return [self._decorate_loan(row) for row in rows]

    def get_circulation_history(self, student_id):
        """Return {'borrowed': [...], 'reserved': [...], 'returned': [...]}."""
        rows = db_manager.execute_query(
            "SELECT ub.BookId AS book_id, b.BookName AS title, ub.BorrowTime AS borrow_time, "
            "ub.ReturnTime AS return_time, ub.BorrowState AS borrow_state, "
            "ub.BookingState AS booking_state FROM user_book ub "
            "JOIN book b ON b.BookId = ub.BookId WHERE ub.StudentId = ? "
            "ORDER BY ub.BorrowTime DESC, ub.BookId", (clean_text(student_id),))
        result = {"borrowed": [], "reserved": [], "returned": []}
        for row in rows:
            if int(row["borrow_state"] or 0) == 1:
                result["borrowed"].append(self._decorate_loan(row))
            elif int(row["booking_state"] or 0) > 0:
                result["reserved"].append({
                    "book_id": row["book_id"], "title": row["title"],
                    "queue": row["booking_state"],
                    "requested": str(row["borrow_time"])[:10]})
            else:
                result["returned"].append({
                    "book_id": row["book_id"], "title": row["title"],
                    "borrow_time": str(row["borrow_time"])[:10],
                    "return_time": str(row["return_time"])[:10] if row["return_time"] else "-"})
        return result

    def get_all_active_loans(self):
        rows = db_manager.execute_query(
            "SELECT ub.StudentId AS student_id, u.Name AS name, ub.BookId AS book_id, "
            "b.BookName AS title, ub.BorrowTime AS borrow_time FROM user_book ub "
            "JOIN user u ON u.StudentId = ub.StudentId JOIN book b ON b.BookId = ub.BookId "
            "WHERE ub.BorrowState = 1 ORDER BY ub.BorrowTime")
        return [self._decorate_loan(row) for row in rows]

    def get_reservation_queue(self, book_id):
        rows = db_manager.execute_query(
            "SELECT ub.StudentId AS student_id, u.Name AS name, ub.BookingState AS queue, "
            "ub.BorrowTime AS requested FROM user_book ub "
            "JOIN user u ON u.StudentId = ub.StudentId "
            "WHERE ub.BookId = ? AND ub.BookingState > 0 ORDER BY ub.BookingState",
            (clean_text(book_id),))
        for row in rows:
            row["requested"] = str(row["requested"])[:10]
        return rows


borrow_service = BorrowService()
