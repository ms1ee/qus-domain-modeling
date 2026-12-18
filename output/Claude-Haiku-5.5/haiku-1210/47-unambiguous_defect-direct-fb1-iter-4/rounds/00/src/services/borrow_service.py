"""Circulation: borrowing, returning, reservation queue and loan queries."""

import datetime

from config.settings import BUSINESS_RULES
from services.auth_service import auth_service
from utils.database import BusinessRuleError, DatabaseError, db_manager, fetch_all
from utils.logger import log_operation

DB_FAILURE_MESSAGE = "The operation was rolled back because of a database error. Please try again later."


def _clean(value) -> str:
    return "" if value is None else str(value).strip()


def _count(conn, sql, params=()) -> int:
    return fetch_all(conn, sql, params)[0]["total"]


def _load_context(conn, student_id, book_id):
    """Fetch the user, book and existing user_book record, or raise a business error."""
    users = fetch_all(conn, "SELECT StudentId, IsAdmin FROM user WHERE StudentId = ?", (student_id,))
    if not users:
        raise BusinessRuleError("Identity check failed: this student ID is not registered.")
    books = fetch_all(
        conn,
        "SELECT BookId, BookName, NumStorage, NumCanBorrow, NumBookinged FROM book WHERE BookId = ?",
        (book_id,))
    if not books:
        raise BusinessRuleError(f"Book ID '{book_id}' was not found in the catalogue.")
    record = fetch_all(conn, "SELECT * FROM user_book WHERE StudentId = ? AND BookId = ?",
                       (student_id, book_id))
    return users[0], books[0], (record[0] if record else None)


def _remove_from_queue(conn, book_id, position):
    """Remove a reservation at ``position``: shift later entries up and free one slot."""
    conn.execute(
        "UPDATE user_book SET BookingState = BookingState - 1 WHERE BookId = ? AND BookingState > ?",
        (book_id, position))
    conn.execute("UPDATE book SET NumBookinged = NumBookinged - 1 WHERE BookId = ?", (book_id,))


class BorrowService:
    """Borrowing rules: identity, stock, duplicates, limits, reservation priority."""

    def max_loans_for(self, is_admin) -> int:
        return BUSINESS_RULES["max_loans_admin"] if is_admin else BUSINESS_RULES["max_loans_user"]

    @staticmethod
    def _parse_date(text):
        try:
            return datetime.date.fromisoformat(str(text)[:10])
        except (TypeError, ValueError):
            return None

    def _with_due(self, row) -> dict:
        item = dict(row)
        if int(item.get("BorrowState") or 0) == 1:
            borrowed = self._parse_date(item.get("BorrowTime"))
            if borrowed:
                due = borrowed + datetime.timedelta(days=BUSINESS_RULES["loan_period_days"])
                item["DueDate"] = due.isoformat()
                item["Overdue"] = datetime.date.today() > due
        return item

    # ----- borrowing -------------------------------------------------------
    def borrow_book(self, student_id, book_id):
        """Borrow a book. Returns ``(bool success, str message)``."""
        student_id = _clean(student_id)
        book_id = _clean(book_id)
        if not student_id or not book_id:
            return False, "Student ID and book ID are required."
        today = datetime.date.today()
        try:
            with db_manager.transaction() as conn:
                user, book, rec = _load_context(conn, student_id, book_id)
                is_admin = int(user["IsAdmin"] or 0) == 1
                title = book["BookName"]
                if rec and int(rec["BorrowState"] or 0) == 1:
                    raise BusinessRuleError(f"Duplicate borrowing: you already have '{title}' on loan.")
                limit = self.max_loans_for(is_admin)
                active = _count(conn,
                                "SELECT COUNT(*) AS total FROM user_book WHERE StudentId = ? AND BorrowState = 1",
                                (student_id,))
                if active >= limit:
                    raise BusinessRuleError(
                        f"Borrowing limit reached: you may hold at most {limit} books at a time. "
                        "Return a book first.")
                queue_position = int(rec["BookingState"] or 0) if rec else 0
                ahead = queue_position - 1 if queue_position > 0 else int(book["NumBookinged"] or 0)
                available = int(book["NumCanBorrow"] or 0)
                if available <= 0:
                    raise BusinessRuleError(
                        f"Insufficient stock: no copies of '{title}' are available. "
                        "Use the reserve function to join the queue.")
                if available <= ahead:
                    raise BusinessRuleError(
                        f"All available copies of '{title}' are reserved for users ahead of you. "
                        "Use the reserve function to join the queue.")
                conn.execute(
                    "UPDATE book SET NumStorage = NumStorage - 1, NumCanBorrow = NumCanBorrow - 1 "
                    "WHERE BookId = ?", (book_id,))
                if queue_position > 0:
                    conn.execute(
                        "UPDATE user_book SET BorrowTime = ?, ReturnTime = NULL, BorrowState = 1, "
                        "BookingState = 0 WHERE StudentId = ? AND BookId = ?",
                        (today.isoformat(), student_id, book_id))
                    _remove_from_queue(conn, book_id, queue_position)
                elif rec:
                    conn.execute(
                        "UPDATE user_book SET BorrowTime = ?, ReturnTime = NULL, BorrowState = 1, "
                        "BookingState = 0 WHERE StudentId = ? AND BookId = ?",
                        (today.isoformat(), student_id, book_id))
                else:
                    conn.execute(
                        "INSERT INTO user_book (StudentId, BookId, BorrowTime, ReturnTime, BorrowState, BookingState) "
                        "VALUES (?, ?, ?, NULL, 1, 0)",
                        (student_id, book_id, today.isoformat()))
                due = today + datetime.timedelta(days=BUSINESS_RULES["loan_period_days"])
        except BusinessRuleError as exc:
            return False, str(exc)
        except DatabaseError:
            return False, DB_FAILURE_MESSAGE
        log_operation("borrow", student_id, f"borrowed book {book_id}, due {due.isoformat()}")
        return True, (f"Borrow successful! '{title}' (ID: {book_id}) is due on {due.isoformat()}. "
                      f"Loans used: {active + 1}/{limit}.")

    # ----- returning -------------------------------------------------------
    def return_book(self, student_id, book_id):
        """Return a borrowed book and process the reservation queue."""
        student_id = _clean(student_id)
        book_id = _clean(book_id)
        today = datetime.date.today()
        try:
            with db_manager.transaction() as conn:
                rows = fetch_all(conn,
                                 "SELECT * FROM user_book WHERE StudentId = ? AND BookId = ? AND BorrowState = 1",
                                 (student_id, book_id))
                if not rows:
                    raise BusinessRuleError("No active loan was found for this student and book.")
                book_rows = fetch_all(conn, "SELECT BookName FROM book WHERE BookId = ?", (book_id,))
                title = book_rows[0]["BookName"] if book_rows else book_id
                borrowed = self._parse_date(rows[0]["BorrowTime"])
                conn.execute(
                    "UPDATE user_book SET BorrowState = 0, ReturnTime = ?, BookingState = 0 "
                    "WHERE StudentId = ? AND BookId = ?",
                    (today.isoformat(), student_id, book_id))
                conn.execute(
                    "UPDATE book SET NumStorage = NumStorage + 1, NumCanBorrow = NumCanBorrow + 1 "
                    "WHERE BookId = ?", (book_id,))
                waiting = fetch_all(
                    conn,
                    "SELECT StudentId FROM user_book WHERE BookId = ? AND BookingState > 0 "
                    "ORDER BY BookingState LIMIT 1", (book_id,))
        except BusinessRuleError as exc:
            return False, str(exc)
        except DatabaseError:
            return False, DB_FAILURE_MESSAGE
        message = f"Return successful: '{title}' (ID: {book_id}) returned on {today.isoformat()}."
        if borrowed:
            due = borrowed + datetime.timedelta(days=BUSINESS_RULES["loan_period_days"])
            if today > due:
                message += f" Note: returned {(today - due).days} day(s) after the due date."
        if waiting:
            next_student = waiting[0]["StudentId"]
            message += f" Reservation queue: student {next_student} (queue position 1) may now borrow it."
            log_operation("reservation_notice", next_student, f"copy of book {book_id} available")
        log_operation("return", student_id, f"returned book {book_id}")
        return True, message

    # ----- reservations ----------------------------------------------------
    def reserve_book(self, student_id, book_id):
        """Join the reservation queue for a book with no free copies."""
        student_id = _clean(student_id)
        book_id = _clean(book_id)
        if not student_id or not book_id:
            return False, "Student ID and book ID are required."
        today = datetime.date.today().isoformat()
        try:
            with db_manager.transaction() as conn:
                _user, book, rec = _load_context(conn, student_id, book_id)
                title = book["BookName"]
                if rec and int(rec["BorrowState"] or 0) == 1:
                    raise BusinessRuleError(f"You already have '{title}' on loan.")
                if rec and int(rec["BookingState"] or 0) > 0:
                    raise BusinessRuleError(
                        f"You are already in the reservation queue for '{title}' "
                        f"at position {rec['BookingState']}.")
                available = int(book["NumCanBorrow"] or 0)
                reserved = int(book["NumBookinged"] or 0)
                if available > reserved:
                    raise BusinessRuleError(
                        f"Copies of '{title}' are available now. Please borrow it directly instead of reserving.")
                on_loan = _count(conn,
                                 "SELECT COUNT(*) AS total FROM user_book WHERE BookId = ? AND BorrowState = 1",
                                 (book_id,))
                capacity = int(book["NumStorage"] or 0) + on_loan
                if reserved >= capacity:
                    raise BusinessRuleError(
                        f"The reservation queue for '{title}' is full (maximum {capacity}).")
                position = reserved + 1
                conn.execute("UPDATE book SET NumBookinged = NumBookinged + 1 WHERE BookId = ?", (book_id,))
                if rec:
                    conn.execute(
                        "UPDATE user_book SET BookingState = ? WHERE StudentId = ? AND BookId = ?",
                        (position, student_id, book_id))
                else:
                    conn.execute(
                        "INSERT INTO user_book (StudentId, BookId, BorrowTime, ReturnTime, BorrowState, BookingState) "
                        "VALUES (?, ?, ?, NULL, 0, ?)",
                        (student_id, book_id, today, position))
        except BusinessRuleError as exc:
            return False, str(exc)
        except DatabaseError:
            return False, DB_FAILURE_MESSAGE
        log_operation("reserve", student_id, f"reserved book {book_id} at queue {position}")
        return True, (f"Reservation confirmed for '{title}'. Your queue number is {position}. "
                      "You can borrow it when a copy is returned to you in queue order.")

    # ----- queries ---------------------------------------------------------
    def get_user_loans(self, student_id) -> dict:
        """Return current loans, reservations and past records for a user."""
        result = {"current": [], "reservations": [], "history": []}
        try:
            rows = db_manager.execute_query(
                """SELECT u.StudentId, u.BookId, b.BookName, u.BorrowTime, u.ReturnTime,
                          u.BorrowState, u.BookingState
                   FROM user_book u JOIN book b ON b.BookId = u.BookId
                   WHERE u.StudentId = ? ORDER BY u.BorrowTime DESC""",
                (_clean(student_id),))
        except DatabaseError:
            return result
        for row in rows:
            item = self._with_due(row)
            if int(row["BorrowState"] or 0) == 1:
                result["current"].append(item)
            elif int(row["BookingState"] or 0) > 0:
                item["QueuePosition"] = int(row["BookingState"])
                result["reservations"].append(item)
            elif row["ReturnTime"]:
                result["history"].append(item)
        result["reservations"].sort(key=lambda r: r["QueuePosition"])
        return result

    def get_all_active_loans(self) -> list:
        try:
            rows = db_manager.execute_query(
                """SELECT u.StudentId, us.Name, u.BookId, b.BookName, u.BorrowTime, u.BorrowState,
                          u.BookingState
                   FROM user_book u
                   JOIN book b ON b.BookId = u.BookId
                   JOIN user us ON us.StudentId = u.StudentId
                   WHERE u.BorrowState = 1 ORDER BY u.BorrowTime""")
        except DatabaseError:
            return []
        return [self._with_due(row) for row in rows]

    def get_all_reservations(self) -> list:
        try:
            rows = db_manager.execute_query(
                """SELECT u.StudentId, us.Name, u.BookId, b.BookName, u.BookingState AS QueuePosition
                   FROM user_book u
                   JOIN book b ON b.BookId = u.BookId
                   JOIN user us ON us.StudentId = u.StudentId
                   WHERE u.BookingState > 0 ORDER BY u.BookId, u.BookingState""")
        except DatabaseError:
            return []
        return [dict(row) for row in rows]


borrow_service = BorrowService()
