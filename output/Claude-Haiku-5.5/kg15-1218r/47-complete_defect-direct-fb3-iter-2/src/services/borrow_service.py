"""Circulation service: borrowing, returning, reservations and circulation queries."""

from datetime import date, timedelta

from config.settings import BUSINESS_CONFIG
from services.auth_service import auth_service
from services.book_service import book_service
from services.errors import BusinessRuleError
from utils.database import DatabaseError, db_manager
from utils.logger import log_operation
from utils.validators import validator

MAX_BORROW_LIMIT = BUSINESS_CONFIG["max_borrow_limit"]
LOAN_PERIOD_DAYS = BUSINESS_CONFIG["loan_period_days"]

HISTORY_SQL = (
    "SELECT ub.Id, ub.BookId, ub.BorrowTime, ub.ReturnTime, ub.BorrowState, ub.BookingState, "
    "b.BookName, b.Auth FROM user_book ub LEFT JOIN book b ON b.BookId = ub.BookId "
    "WHERE ub.StudentId = ? ORDER BY ub.BorrowTime DESC, ub.Id DESC"
)

ACTIVE_LOANS_SQL = (
    "SELECT ub.Id, ub.StudentId, ub.BookId, ub.BorrowTime, u.Name, b.BookName "
    "FROM user_book ub LEFT JOIN user u ON u.StudentId = ub.StudentId "
    "LEFT JOIN book b ON b.BookId = ub.BookId "
    "WHERE ub.BorrowState = 1 ORDER BY ub.BorrowTime, ub.Id"
)

RESERVATIONS_SQL = (
    "SELECT ub.Id, ub.StudentId, ub.BookId, ub.BorrowTime, ub.BookingState, u.Name, b.BookName "
    "FROM user_book ub LEFT JOIN user u ON u.StudentId = ub.StudentId "
    "LEFT JOIN book b ON b.BookId = ub.BookId "
    "WHERE ub.BorrowState = 0 AND ub.BookingState > 0 ORDER BY b.BookName, ub.BookingState"
)


def _today_str():
    return date.today().isoformat()


def _due_date(borrow_date_str):
    borrowed = date.fromisoformat(str(borrow_date_str)[:10])
    return borrowed + timedelta(days=LOAN_PERIOD_DAYS)


def _overdue_days(borrow_date_str, today=None):
    try:
        due = _due_date(borrow_date_str)
    except (TypeError, ValueError):
        return 0
    today = today or date.today()
    days = (today - due).days
    return days if days > 0 else 0


class BorrowService:
    def __init__(self):
        self.max_borrow_limit = MAX_BORROW_LIMIT
        self.loan_period_days = LOAN_PERIOD_DAYS

    # ------------------------------------------------------------------
    # Helpers (used inside transactions)
    # ------------------------------------------------------------------
    @staticmethod
    def _validate_ids(student_id, book_id):
        ok, err = validator.validate_student_id(student_id)
        if not ok:
            return False, err
        text = "" if book_id is None else str(book_id).strip()
        if not text:
            return False, "Book ID cannot be empty."
        if len(text) > 30:
            return False, "Book ID is too long (max 30 characters)."
        return True, ""

    @staticmethod
    def _user_exists(conn, student_id):
        return bool(db_manager.query_on(conn, "SELECT StudentId FROM user WHERE StudentId = ?", (student_id,)))

    @staticmethod
    def _get_book(conn, book_id):
        rows = db_manager.query_on(conn, "SELECT * FROM book WHERE BookId = ?", (book_id,))
        return rows[0] if rows else None

    @staticmethod
    def _find_active_loan(conn, student_id, book_id):
        rows = db_manager.query_on(
            conn,
            "SELECT Id, BorrowTime FROM user_book WHERE StudentId = ? AND BookId = ? AND BorrowState = 1 ORDER BY Id LIMIT 1",
            (student_id, book_id),
        )
        return rows[0] if rows else None

    @staticmethod
    def _find_reservation(conn, student_id, book_id):
        rows = db_manager.query_on(
            conn,
            "SELECT Id, BookingState FROM user_book WHERE StudentId = ? AND BookId = ? "
            "AND BorrowState = 0 AND BookingState > 0 LIMIT 1",
            (student_id, book_id),
        )
        return rows[0] if rows else None

    @staticmethod
    def _count_active_loans(conn, student_id):
        rows = db_manager.query_on(
            conn, "SELECT COUNT(*) AS cnt FROM user_book WHERE StudentId = ? AND BorrowState = 1", (student_id,)
        )
        return int(rows[0]["cnt"])

    @staticmethod
    def _loans_out_for_book(conn, book_id):
        rows = db_manager.query_on(
            conn, "SELECT COUNT(*) AS cnt FROM user_book WHERE BookId = ? AND BorrowState = 1", (book_id,)
        )
        return int(rows[0]["cnt"])

    def _available_copies(self, conn, book):
        """Copies that can be lent now: stock quantity minus copies currently on loan."""
        return max(0, int(book["NumStorage"]) - self._loans_out_for_book(conn, book["BookId"]))

    def _sync_available(self, conn, book_id):
        """Recalculate NumCanBorrow from stock and active loans. Returns the available count."""
        book = self._get_book(conn, book_id)
        if book is None:
            return 0
        available = self._available_copies(conn, book)
        db_manager.update_on(
            conn,
            "UPDATE book SET NumCanBorrow = ?, UpdateTime = CURRENT_TIMESTAMP WHERE BookId = ?",
            (available, book_id),
        )
        return available

    @staticmethod
    def _next_queue_position(conn, book_id):
        rows = db_manager.query_on(
            conn,
            "SELECT COALESCE(MAX(BookingState), 0) AS mx FROM user_book "
            "WHERE BookId = ? AND BorrowState = 0 AND BookingState > 0",
            (book_id,),
        )
        return int(rows[0]["mx"]) + 1

    @staticmethod
    def _reservation_queue(conn, book_id):
        return db_manager.query_on(
            conn,
            "SELECT Id, StudentId FROM user_book WHERE BookId = ? AND BorrowState = 0 AND BookingState > 0 "
            "ORDER BY BookingState, Id",
            (book_id,),
        )

    def _renumber_queue(self, conn, book_id):
        for position, entry in enumerate(self._reservation_queue(conn, book_id), start=1):
            db_manager.update_on(conn, "UPDATE user_book SET BookingState = ? WHERE Id = ?", (position, entry["Id"]))

    def _process_reservation_queue(self, conn, book_id, title):
        """Automatically lend a returned copy to the first eligible reservation. Returns a notice or None."""
        fulfilled = None
        for entry in self._reservation_queue(conn, book_id):
            book = self._get_book(conn, book_id)
            if book is None or self._available_copies(conn, book) <= 0:
                break
            student = entry["StudentId"]
            if self._count_active_loans(conn, student) >= self.max_borrow_limit:
                continue  # this reader is at the limit; try the next in the queue
            today = _today_str()
            db_manager.update_on(
                conn,
                "UPDATE user_book SET BorrowState = 1, BookingState = 0, BorrowTime = ?, "
                "UpdateTime = CURRENT_TIMESTAMP WHERE Id = ?",
                (today, entry["Id"]),
            )
            db_manager.update_on(
                conn,
                "UPDATE book SET NumBookinged = NumBookinged - 1, UpdateTime = CURRENT_TIMESTAMP "
                "WHERE BookId = ? AND NumBookinged > 0",
                (book_id,),
            )
            self._sync_available(conn, book_id)
            fulfilled = (student, today)
            break
        self._renumber_queue(conn, book_id)
        if fulfilled is None:
            return None
        student, today = fulfilled
        due = _due_date(today).isoformat()
        log_operation("RESERVATION_FULFILLED", student, f"book={book_id} auto-borrowed")
        return (
            f"'{title}' is now available and has been automatically borrowed for reserved "
            f"user {student} (due {due})."
        )

    # ------------------------------------------------------------------
    # Circulation operations
    # ------------------------------------------------------------------
    def borrow_book(self, student_id, book_id):
        """Borrow a book for a student. Returns (success, message)."""
        ok, err = self._validate_ids(student_id, book_id)
        if not ok:
            return False, err
        ok, err = auth_service.check_session(student_id)
        if not ok:
            return False, err
        student_id = str(student_id).strip()
        book_id = str(book_id).strip()
        today = _today_str()
        title, available_now = "", 0
        try:
            with db_manager.transaction() as conn:
                if not self._user_exists(conn, student_id):
                    raise BusinessRuleError("User account not found.")
                book = self._get_book(conn, book_id)
                if book is None:
                    raise BusinessRuleError(f"Book ID '{book_id}' does not exist.")
                title = book["BookName"]
                if self._find_active_loan(conn, student_id, book_id):
                    raise BusinessRuleError(
                        f"You already have '{title}' on loan. Return it before borrowing it again."
                    )
                if self._find_reservation(conn, student_id, book_id):
                    raise BusinessRuleError(
                        "You already have a reservation for this book. It will be lent to you automatically "
                        "when a copy is returned."
                    )
                if self._count_active_loans(conn, student_id) >= self.max_borrow_limit:
                    raise BusinessRuleError(
                        f"Borrowing limit reached: at most {self.max_borrow_limit} books can be on loan at once. "
                        "Please return a book first."
                    )
                if self._available_copies(conn, book) <= 0:
                    raise BusinessRuleError(
                        f"Insufficient stock: no copies of '{title}' are available. You may reserve it instead."
                    )
                db_manager.update_on(
                    conn,
                    "INSERT INTO user_book (StudentId, BookId, BorrowTime, ReturnTime, BorrowState, BookingState) "
                    "VALUES (?, ?, ?, NULL, 1, 0)",
                    (student_id, book_id, today),
                )
                available_now = self._sync_available(conn, book_id)
        except BusinessRuleError as exc:
            return False, str(exc)
        except DatabaseError as exc:
            return False, exc.user_message
        due = _due_date(today).isoformat()
        log_operation("BORROW", student_id, f"book={book_id} due={due}")
        return True, (
            f"Borrow successful! '{title}' (ID: {book_id}) borrowed on {today}.\n"
            f"  Due date: {due} ({self.loan_period_days}-day loan period).\n"
            f"  Copies still available: {available_now}."
        )

    def return_book(self, student_id, book_id):
        """Return a borrowed book. Returns (success, message)."""
        ok, err = self._validate_ids(student_id, book_id)
        if not ok:
            return False, err
        student_id = str(student_id).strip()
        book_id = str(book_id).strip()
        today = _today_str()
        title, overdue, notice = "", 0, None
        try:
            with db_manager.transaction() as conn:
                loan = self._find_active_loan(conn, student_id, book_id)
                if loan is None:
                    raise BusinessRuleError("No active loan of this book was found under your student ID.")
                book = self._get_book(conn, book_id)
                if book is None:
                    raise BusinessRuleError("Book record not found.")
                title = book["BookName"]
                overdue = _overdue_days(loan["BorrowTime"])
                db_manager.update_on(
                    conn,
                    "UPDATE user_book SET BorrowState = 0, ReturnTime = ?, UpdateTime = CURRENT_TIMESTAMP WHERE Id = ?",
                    (today, loan["Id"]),
                )
                self._sync_available(conn, book_id)
                notice = self._process_reservation_queue(conn, book_id, title)
        except BusinessRuleError as exc:
            return False, str(exc)
        except DatabaseError as exc:
            return False, exc.user_message
        message = f"Return successful! '{title}' (ID: {book_id}) returned on {today}."
        if overdue > 0:
            message += f"\n  Note: the book was returned {overdue} day(s) after its due date."
        if notice:
            message += f"\n  Notification: {notice}"
        log_operation("RETURN", student_id, f"book={book_id} overdue_days={overdue}")
        return True, message

    def reserve_book(self, student_id, book_id):
        """Join the reservation queue for a book that is out of stock. Returns (success, message)."""
        ok, err = self._validate_ids(student_id, book_id)
        if not ok:
            return False, err
        student_id = str(student_id).strip()
        book_id = str(book_id).strip()
        today = _today_str()
        title, position = "", 0
        try:
            with db_manager.transaction() as conn:
                if not self._user_exists(conn, student_id):
                    raise BusinessRuleError("User account not found.")
                book = self._get_book(conn, book_id)
                if book is None:
                    raise BusinessRuleError(f"Book ID '{book_id}' does not exist.")
                title = book["BookName"]
                if self._find_active_loan(conn, student_id, book_id):
                    raise BusinessRuleError(f"You already have '{title}' on loan.")
                existing = self._find_reservation(conn, student_id, book_id)
                if existing:
                    raise BusinessRuleError(
                        f"You are already in the reservation queue for '{title}' (position {existing['BookingState']})."
                    )
                if self._available_copies(conn, book) > 0:
                    raise BusinessRuleError(
                        f"'{title}' is currently available. Please borrow it directly instead of reserving."
                    )
                if int(book["NumBookinged"]) >= int(book["NumStorage"]):
                    raise BusinessRuleError(
                        f"The reservation queue for '{title}' is full (reservations cannot exceed the stock quantity)."
                    )
                position = self._next_queue_position(conn, book_id)
                db_manager.update_on(
                    conn,
                    "UPDATE book SET NumBookinged = NumBookinged + 1, UpdateTime = CURRENT_TIMESTAMP WHERE BookId = ?",
                    (book_id,),
                )
                db_manager.update_on(
                    conn,
                    "INSERT INTO user_book (StudentId, BookId, BorrowTime, ReturnTime, BorrowState, BookingState) "
                    "VALUES (?, ?, ?, NULL, 0, ?)",
                    (student_id, book_id, today, position),
                )
        except BusinessRuleError as exc:
            return False, str(exc)
        except DatabaseError as exc:
            return False, exc.user_message
        log_operation("RESERVE", student_id, f"book={book_id} queue={position}")
        return True, (
            f"Reservation successful! You are number {position} in the queue for '{title}' (ID: {book_id}).\n"
            "  You will be lent a copy automatically when one is returned."
        )

    def cancel_reservation(self, student_id, book_id):
        """Remove the student's reservation for a book. Returns (success, message)."""
        ok, err = self._validate_ids(student_id, book_id)
        if not ok:
            return False, err
        student_id = str(student_id).strip()
        book_id = str(book_id).strip()
        try:
            with db_manager.transaction() as conn:
                existing = self._find_reservation(conn, student_id, book_id)
                if existing is None:
                    raise BusinessRuleError("You have no reservation for this book.")
                db_manager.update_on(conn, "DELETE FROM user_book WHERE Id = ?", (existing["Id"],))
                db_manager.update_on(
                    conn,
                    "UPDATE book SET NumBookinged = NumBookinged - 1, UpdateTime = CURRENT_TIMESTAMP "
                    "WHERE BookId = ? AND NumBookinged > 0",
                    (book_id,),
                )
                self._renumber_queue(conn, book_id)
        except BusinessRuleError as exc:
            return False, str(exc)
        except DatabaseError as exc:
            return False, exc.user_message
        log_operation("RESERVATION_CANCEL", student_id, f"book={book_id}")
        return True, "Reservation cancelled. The queue positions of other readers have been updated."

    # ------------------------------------------------------------------
    # Queries
    # ------------------------------------------------------------------
    def get_user_history(self, student_id):
        """Return {'current': [...], 'reservations': [...], 'history': [...]} or None on failure."""
        ok, _ = validator.validate_student_id(student_id)
        if not ok:
            return None
        try:
            rows = db_manager.execute_query(HISTORY_SQL, (str(student_id).strip(),))
        except DatabaseError:
            return None
        result = {"current": [], "reservations": [], "history": []}
        for row in rows:
            entry = {
                "book_id": row["BookId"],
                "title": row["BookName"] or "(book removed)",
                "author": row["Auth"] or "",
                "borrow_date": row["BorrowTime"],
                "return_date": row["ReturnTime"] or "-",
            }
            if row["BorrowState"] == 1:
                due = _due_date(row["BorrowTime"]).isoformat()
                days = _overdue_days(row["BorrowTime"])
                entry["due_date"] = due
                entry["status"] = f"Overdue ({days} days)" if days > 0 else "Borrowed"
                result["current"].append(entry)
            elif row["BookingState"] and row["BookingState"] > 0:
                entry["status"] = f"Reserved (queue #{row['BookingState']})"
                result["reservations"].append(entry)
            else:
                entry["status"] = "Returned"
                result["history"].append(entry)
        return result

    @staticmethod
    def _loan_entry(row, status_override=None):
        due = _due_date(row["BorrowTime"]).isoformat()
        days = _overdue_days(row["BorrowTime"])
        status = status_override or (f"Overdue ({days} days)" if days > 0 else "On loan")
        return {
            "student_id": row["StudentId"],
            "name": row["Name"] or "",
            "book_id": row["BookId"],
            "title": row["BookName"] or "",
            "borrow_date": row["BorrowTime"],
            "due_date": due,
            "status": status,
            "queue_position": None,
            "overdue_days": days,
        }

    @staticmethod
    def _reservation_entry(row):
        return {
            "student_id": row["StudentId"],
            "name": row["Name"] or "",
            "book_id": row["BookId"],
            "title": row["BookName"] or "",
            "borrow_date": row["BorrowTime"],
            "due_date": "-",
            "status": "Waiting",
            "queue_position": row["BookingState"],
            "overdue_days": 0,
        }

    def get_active_loans(self):
        try:
            rows = db_manager.execute_query(ACTIVE_LOANS_SQL)
        except DatabaseError:
            return []
        return [self._loan_entry(row) for row in rows]

    def get_overdue_loans(self):
        return [entry for entry in self.get_active_loans() if entry["overdue_days"] > 0]

    def get_reservations(self):
        try:
            rows = db_manager.execute_query(RESERVATIONS_SQL)
        except DatabaseError:
            return []
        return [self._reservation_entry(row) for row in rows]

    def get_book_status(self, book_id):
        """Return {'book', 'loans', 'reservations'} for a book, or None if it does not exist."""
        book = book_service.get_book_by_id(book_id)
        if book is None:
            return None
        loans = [entry for entry in self.get_active_loans() if entry["book_id"] == book.book_id]
        queue = [entry for entry in self.get_reservations() if entry["book_id"] == book.book_id]
        return {"book": book, "loans": loans, "reservations": queue}


borrow_service = BorrowService()
