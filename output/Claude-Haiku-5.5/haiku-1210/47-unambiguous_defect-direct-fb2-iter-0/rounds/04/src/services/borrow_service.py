"""Circulation service: borrowing, returning, reservations and loan queries."""
from datetime import date, timedelta

from config.settings import BUSINESS_RULES
from services.auth_service import auth_service, current_actor
from services.reservation_queue import next_queue_position, release_reservation
from utils.database import RuleViolation, db_manager, safe_operation
from utils.logger import log_operation, log_system_event
from utils.validators import clean_text


def parse_iso_date(value):
    return date.fromisoformat(str(value)[:10])


def due_date_for(borrow_time):
    return parse_iso_date(borrow_time) + timedelta(days=BUSINESS_RULES["loan_period_days"])


def loan_view(row, today=None):
    """Add DueDate and Overdue fields to a loan record."""
    today = today or date.today()
    data = dict(row)
    due = due_date_for(data["BorrowTime"])
    data["DueDate"] = due.isoformat()
    data["Overdue"] = today > due
    return data


def _check_session_owns(student_id):
    """Regular logged-in users may only act on their own account. Administrators may act for anyone."""
    session = auth_service.current_user
    if session is None or auth_service.is_admin():
        return None
    if session["StudentId"] != student_id:
        return "Access denied: you can only perform circulation actions on your own account."
    return None


class BorrowService:
    @staticmethod
    def borrow_limit_for(is_admin):
        key = "admin_borrow_limit" if int(is_admin or 0) == 1 else "user_borrow_limit"
        return BUSINESS_RULES[key]

    @staticmethod
    def _write_loan(conn, sid, bid, start):
        exists = conn.execute("SELECT 1 FROM user_book WHERE StudentId = ? AND BookId = ?",
                              (sid, bid)).fetchone()
        if exists:
            conn.execute(
                "UPDATE user_book SET BorrowTime = ?, ReturnTime = NULL, BorrowState = 1, "
                "BookingState = 0, UpdateTime = CURRENT_TIMESTAMP WHERE StudentId = ? AND BookId = ?",
                (start.isoformat(), sid, bid))
        else:
            conn.execute(
                "INSERT INTO user_book (StudentId, BookId, BorrowTime, ReturnTime, BorrowState, BookingState) "
                "VALUES (?, ?, ?, NULL, 1, 0)",
                (sid, bid, start.isoformat()))

    @staticmethod
    def _write_reservation(conn, sid, bid, position, start):
        exists = conn.execute("SELECT 1 FROM user_book WHERE StudentId = ? AND BookId = ?",
                              (sid, bid)).fetchone()
        if exists:
            conn.execute(
                "UPDATE user_book SET BorrowState = 0, BorrowTime = ?, ReturnTime = NULL, "
                "BookingState = ?, UpdateTime = CURRENT_TIMESTAMP WHERE StudentId = ? AND BookId = ?",
                (start.isoformat(), position, sid, bid))
        else:
            conn.execute(
                "INSERT INTO user_book (StudentId, BookId, BorrowTime, ReturnTime, BorrowState, BookingState) "
                "VALUES (?, ?, ?, NULL, 0, ?)",
                (sid, bid, start.isoformat(), position))

    @safe_operation()
    def borrow_book(self, student_id, book_id):
        """Borrow a book after authentication, identity, stock, duplicate, limit and queue checks."""
        if auth_service.current_user is None:
            return False, "Authentication required: please log in before borrowing a book."
        sid = clean_text(student_id)
        bid = clean_text(book_id)
        if not sid or not bid:
            return False, "Student ID and Book ID are required."
        denied = _check_session_owns(sid)
        if denied:
            return False, denied
        today = date.today()
        with db_manager.transaction() as conn:
            user = conn.execute("SELECT StudentId, Name, IsAdmin FROM user WHERE StudentId = ?",
                                (sid,)).fetchone()
            if user is None:
                raise RuleViolation("Identity verification failed: this student ID is not registered.")
            book = conn.execute("SELECT * FROM book WHERE BookId = ?", (bid,)).fetchone()
            if book is None:
                raise RuleViolation("Book not found. Please check the book ID.")
            current = conn.execute(
                "SELECT BookId FROM user_book WHERE StudentId = ? AND BorrowState = 1", (sid,)).fetchall()
            if any(row["BookId"] == bid for row in current):
                raise RuleViolation(f"Duplicate borrow: '{book['BookName']}' is already on loan to you. Return it first.")
            limit = self.borrow_limit_for(user["IsAdmin"])
            if len(current) >= limit:
                raise RuleViolation(f"Borrowing limit reached: you may hold at most {limit} book(s) at a time.")
            reservation = conn.execute(
                "SELECT BookingState FROM user_book WHERE StudentId = ? AND BookId = ? AND BookingState > 0",
                (sid, bid)).fetchone()
            available = int(book["NumCanBorrow"])
            queued = int(book["NumBookinged"])
            if reservation is None:
                if available <= 0:
                    raise RuleViolation("Insufficient stock: no copies are available. You can reserve this book to join the queue.")
                if available <= queued:
                    raise RuleViolation("All available copies are held for readers in the reservation queue. Please reserve this book.")
            else:
                position = int(reservation["BookingState"])
                if available < position:
                    raise RuleViolation(f"You are number {position} in the reservation queue; no copy is available for you yet.")
                release_reservation(conn, sid, bid)
            conn.execute("UPDATE book SET NumCanBorrow = NumCanBorrow - 1, UpdateTime = CURRENT_TIMESTAMP "
                         "WHERE BookId = ?", (bid,))
            self._write_loan(conn, sid, bid, today)
            left = available - 1
            title = book["BookName"]
        due = today + timedelta(days=BUSINESS_RULES["loan_period_days"])
        log_operation("borrow_book", current_actor() or sid, f"student={sid} book={bid}")
        return True, (f"Borrowed '{title}' (ID: {bid}) successfully. Borrow date: {today.isoformat()}, "
                      f"due date: {due.isoformat()}. Copies still available: {left}.")

    @safe_operation()
    def return_book(self, student_id, book_id):
        """Return a borrowed book, update stock and report the next reservation."""
        sid = clean_text(student_id)
        bid = clean_text(book_id)
        denied = _check_session_owns(sid)
        if denied:
            return False, denied
        today = date.today()
        with db_manager.transaction() as conn:
            loan = conn.execute(
                "SELECT * FROM user_book WHERE StudentId = ? AND BookId = ? AND BorrowState = 1",
                (sid, bid)).fetchone()
            if loan is None:
                raise RuleViolation("No active loan found for this student ID and book ID.")
            book = conn.execute("SELECT * FROM book WHERE BookId = ?", (bid,)).fetchone()
            if book is None:
                raise RuleViolation("Book record not found.")
            conn.execute(
                "UPDATE user_book SET BorrowState = 0, ReturnTime = ?, BookingState = 0, "
                "UpdateTime = CURRENT_TIMESTAMP WHERE StudentId = ? AND BookId = ?",
                (today.isoformat(), sid, bid))
            conn.execute("UPDATE book SET NumCanBorrow = MIN(NumCanBorrow + 1, NumStorage), "
                         "UpdateTime = CURRENT_TIMESTAMP WHERE BookId = ?", (bid,))
            new_available = conn.execute("SELECT NumCanBorrow FROM book WHERE BookId = ?",
                                         (bid,)).fetchone()["NumCanBorrow"]
            head = conn.execute(
                "SELECT ub.StudentId, u.Name FROM user_book ub JOIN user u ON u.StudentId = ub.StudentId "
                "WHERE ub.BookId = ? AND ub.BookingState = 1", (bid,)).fetchone()
            due = due_date_for(loan["BorrowTime"])
            late = (today - due).days if today > due else 0
            title = book["BookName"]
        message = f"Returned '{title}' (ID: {bid}) successfully on {today.isoformat()}."
        if late > 0:
            message += f" The book was {late} day(s) overdue."
        message += f" Copies available: {new_available}."
        if head is not None:
            message += (f"\nNotice: the next reader in the queue is {head['Name']} "
                        f"(Student ID: {head['StudentId']}); the book is ready for their next loan.")
            log_system_event("reservation_notice", f"book={bid} next={head['StudentId']}")
        log_operation("return_book", current_actor() or sid, f"student={sid} book={bid} late_days={late}")
        return True, message

    @safe_operation()
    def reserve_book(self, student_id, book_id):
        """Join the reservation queue for a book that has no free copies."""
        sid = clean_text(student_id)
        bid = clean_text(book_id)
        if not sid or not bid:
            return False, "Student ID and Book ID are required."
        denied = _check_session_owns(sid)
        if denied:
            return False, denied
        today = date.today()
        with db_manager.transaction() as conn:
            user = conn.execute("SELECT StudentId FROM user WHERE StudentId = ?", (sid,)).fetchone()
            if user is None:
                raise RuleViolation("Identity verification failed: this student ID is not registered.")
            book = conn.execute("SELECT * FROM book WHERE BookId = ?", (bid,)).fetchone()
            if book is None:
                raise RuleViolation("Book not found. Please check the book ID.")
            loan = conn.execute(
                "SELECT 1 FROM user_book WHERE StudentId = ? AND BookId = ? AND BorrowState = 1",
                (sid, bid)).fetchone()
            if loan:
                raise RuleViolation("You already have this book on loan; no reservation is needed.")
            existing = conn.execute(
                "SELECT BookingState FROM user_book WHERE StudentId = ? AND BookId = ? AND BookingState > 0",
                (sid, bid)).fetchone()
            if existing:
                raise RuleViolation(f"You are already in the reservation queue for this book (queue number {existing['BookingState']}).")
            available = int(book["NumCanBorrow"])
            queued = int(book["NumBookinged"])
            stock = int(book["NumStorage"])
            if available > queued:
                raise RuleViolation("Copies are currently available. Please borrow the book directly instead of reserving it.")
            if queued >= stock:
                raise RuleViolation("The reservation queue is full for this book.")
            position = next_queue_position(conn, bid)
            self._write_reservation(conn, sid, bid, position, today)
            conn.execute("UPDATE book SET NumBookinged = NumBookinged + 1, UpdateTime = CURRENT_TIMESTAMP "
                         "WHERE BookId = ?", (bid,))
            title = book["BookName"]
        log_operation("reserve_book", current_actor() or sid, f"student={sid} book={bid} queue={position}")
        return True, (f"Reservation successful for '{title}' (ID: {bid}). "
                      f"Your queue number is {position}.")

    @safe_operation()
    def cancel_reservation(self, student_id, book_id):
        """Cancel a reservation and shift the rest of the queue forward."""
        sid = clean_text(student_id)
        bid = clean_text(book_id)
        denied = _check_session_owns(sid)
        if denied:
            return False, denied
        with db_manager.transaction() as conn:
            book = conn.execute("SELECT BookName FROM book WHERE BookId = ?", (bid,)).fetchone()
            if book is None:
                raise RuleViolation("Book not found.")
            if not release_reservation(conn, sid, bid):
                raise RuleViolation("No active reservation found for this student and book.")
            conn.execute(
                "DELETE FROM user_book WHERE StudentId = ? AND BookId = ? AND BorrowState = 0 "
                "AND BookingState = 0 AND ReturnTime IS NULL", (sid, bid))
            title = book["BookName"]
        log_operation("cancel_reservation", current_actor() or sid, f"student={sid} book={bid}")
        return True, f"Reservation for '{title}' (ID: {bid}) has been cancelled."

    @safe_operation(mode="none")
    def get_user_history(self, student_id):
        """Return current loans, reservations and past records for a user."""
        sid = clean_text(student_id)
        rows = db_manager.execute_query(
            "SELECT ub.BookId, b.BookName, ub.BorrowTime, ub.ReturnTime, ub.BorrowState, ub.BookingState "
            "FROM user_book ub JOIN book b ON b.BookId = ub.BookId WHERE ub.StudentId = ? "
            "ORDER BY ub.BorrowTime DESC, ub.BookId", (sid,))
        current, reservations, past = [], [], []
        today = date.today()
        for row in rows:
            if int(row["BorrowState"] or 0) == 1:
                current.append(loan_view(row, today))
            elif int(row["BookingState"] or 0) > 0:
                reservations.append(dict(row))
            elif row["ReturnTime"]:
                past.append(dict(row))
        return {"current_loans": current, "reservations": reservations, "past_records": past}

    @safe_operation(mode="list")
    def get_active_loans(self):
        rows = db_manager.execute_query(
            "SELECT ub.BookId, b.BookName, ub.StudentId, u.Name, ub.BorrowTime "
            "FROM user_book ub JOIN book b ON b.BookId = ub.BookId "
            "JOIN user u ON u.StudentId = ub.StudentId "
            "WHERE ub.BorrowState = 1 ORDER BY ub.BorrowTime, ub.BookId")
        today = date.today()
        return [loan_view(row, today) for row in rows]

    @safe_operation(mode="list")
    def get_reservation_queues(self):
        return db_manager.execute_query(
            "SELECT b.BookId, b.BookName, ub.BookingState AS QueuePosition, ub.StudentId, u.Name "
            "FROM user_book ub JOIN book b ON b.BookId = ub.BookId "
            "JOIN user u ON u.StudentId = ub.StudentId "
            "WHERE ub.BookingState > 0 ORDER BY b.BookName, b.BookId, ub.BookingState")

    @safe_operation(mode="none")
    def get_book_status(self, book_id):
        """Return book details, active loans and the reservation queue, or None if not found."""
        bid = clean_text(book_id)
        rows = db_manager.execute_query("SELECT * FROM book WHERE BookId = ?", (bid,))
        if not rows:
            return None
        today = date.today()
        loan_rows = db_manager.execute_query(
            "SELECT ub.StudentId, u.Name, ub.BorrowTime FROM user_book ub "
            "JOIN user u ON u.StudentId = ub.StudentId "
            "WHERE ub.BookId = ? AND ub.BorrowState = 1 ORDER BY ub.BorrowTime", (bid,))
        loans = [loan_view(row, today) for row in loan_rows]
        queue = db_manager.execute_query(
            "SELECT ub.BookingState AS QueuePosition, ub.StudentId, u.Name FROM user_book ub "
            "JOIN user u ON u.StudentId = ub.StudentId "
            "WHERE ub.BookId = ? AND ub.BookingState > 0 ORDER BY ub.BookingState", (bid,))
        return {"book": rows[0], "loans": loans, "queue": queue}

    @safe_operation(mode="none")
    def count_active_loans(self):
        rows = db_manager.execute_query("SELECT COUNT(*) AS n FROM user_book WHERE BorrowState = 1")
        return int(rows[0]["n"]) if rows else 0

    @safe_operation(mode="none")
    def count_active_reservations(self):
        rows = db_manager.execute_query("SELECT COUNT(*) AS n FROM user_book WHERE BookingState > 0")
        return int(rows[0]["n"]) if rows else 0


borrow_service = BorrowService()
