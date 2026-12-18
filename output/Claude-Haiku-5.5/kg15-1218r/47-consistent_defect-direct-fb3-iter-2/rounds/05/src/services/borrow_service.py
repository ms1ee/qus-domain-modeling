"""Circulation service: borrowing, returning, reservations and personal circulation history."""

from datetime import date, datetime, timedelta

from config.settings import DEFAULT_LOAN_DAYS, MAX_BORROW_ADMIN, MAX_BORROW_USER, MAX_COPIES_PER_USER
from services.auth_service import auth_service
from utils.database import BusinessRuleError, DatabaseError, db_manager
from utils.logger import get_current_actor, log_operation


def _parse_day(text):
    return datetime.strptime(str(text), "%Y-%m-%d").date()


def due_date_for(borrow_time):
    """Return the due date (date object) for a loan that started on borrow_time (YYYY-MM-DD)."""
    return _parse_day(borrow_time) + timedelta(days=DEFAULT_LOAN_DAYS)


class BorrowService:
    """Implements borrowing, returning and reservation rules inside database transactions."""

    @staticmethod
    def _today():
        return date.today()

    @staticmethod
    def _check_inputs(student_id, book_id):
        """Only require non-empty identifiers; existence is verified against the database."""
        sid = (student_id or "").strip()
        bid = (book_id or "").strip()
        if not sid:
            raise BusinessRuleError("Authentication failed: a student ID is required to borrow books.")
        if not bid:
            raise BusinessRuleError("Book ID cannot be empty.")
        return sid, bid

    @staticmethod
    def _check_session(sid):
        """Borrowing requires a logged-in session; regular users may only borrow under their own ID."""
        if auth_service.current_user is None:
            raise BusinessRuleError("Authentication required: please log in before borrowing books.")
        if not auth_service.is_admin() and auth_service.current_user_id() != sid:
            raise BusinessRuleError("Identity verification failed: you may only borrow under your own student ID.")

    @staticmethod
    def _require_user(conn, sid):
        row = conn.execute("SELECT StudentId, IsAdmin FROM user WHERE StudentId = ?", (sid,)).fetchone()
        if row is None:
            raise BusinessRuleError("Identity verification failed: this student ID is not registered.")
        return row

    @staticmethod
    def _require_book(conn, bid):
        row = conn.execute("SELECT * FROM book WHERE BookId = ?", (bid,)).fetchone()
        if row is None:
            raise BusinessRuleError("Book ID does not exist.")
        return row

    @staticmethod
    def _find_reservation(conn, sid, bid):
        return conn.execute(
            "SELECT * FROM user_book WHERE StudentId = ? AND BookId = ? "
            "AND BorrowState = 0 AND BookingState > 0 AND ReturnTime IS NULL",
            (sid, bid),
        ).fetchone()

    @staticmethod
    def _reindex_queue(conn, bid):
        rows = conn.execute(
            "SELECT Id FROM user_book WHERE BookId = ? AND BorrowState = 0 "
            "AND BookingState > 0 AND ReturnTime IS NULL ORDER BY BookingState, Id",
            (bid,),
        ).fetchall()
        for position, row in enumerate(rows, start=1):
            conn.execute("UPDATE user_book SET BookingState = ? WHERE Id = ?", (position, row["Id"]))

    def _remove_reservation(self, conn, reservation_id, bid):
        conn.execute("DELETE FROM user_book WHERE Id = ?", (reservation_id,))
        conn.execute(
            "UPDATE book SET NumBookinged = NumBookinged - 1, UpdateTime = CURRENT_TIMESTAMP WHERE BookId = ?",
            (bid,),
        )
        self._reindex_queue(conn, bid)

    def borrow_book(self, student_id, book_id):
        """Borrow one copy of a book. Returns (success, message)."""
        try:
            sid, bid = self._check_inputs(student_id, book_id)
            self._check_session(sid)
            with db_manager.transaction() as conn:
                user = self._require_user(conn, sid)
                book = self._require_book(conn, bid)
                limit = MAX_BORROW_ADMIN if int(user["IsAdmin"] or 0) == 1 else MAX_BORROW_USER
                active = conn.execute(
                    "SELECT COUNT(*) AS total FROM user_book WHERE StudentId = ? AND BorrowState = 1", (sid,)
                ).fetchone()["total"]
                if active >= limit:
                    raise BusinessRuleError(
                        f"Borrowing limit reached: you may hold at most {limit} books at a time. Return a book first."
                    )
                same = conn.execute(
                    "SELECT COUNT(*) AS total FROM user_book WHERE StudentId = ? AND BookId = ? AND BorrowState = 1",
                    (sid, bid),
                ).fetchone()["total"]
                if same >= MAX_COPIES_PER_USER:
                    raise BusinessRuleError(
                        f"Duplicate borrowing blocked: this book is already borrowed by the current user "
                        f"({same} copies held, maximum {MAX_COPIES_PER_USER})."
                    )
                if book["NumCanBorrow"] <= 0:
                    raise BusinessRuleError(
                        "Insufficient stock: no copies of this book are available. You can reserve it instead."
                    )
                reservation = self._find_reservation(conn, sid, bid)
                if reservation is None and book["NumCanBorrow"] <= book["NumBookinged"]:
                    raise BusinessRuleError(
                        "All available copies are reserved for users waiting in the queue. Please reserve the book."
                    )
                if reservation is not None:
                    self._remove_reservation(conn, reservation["Id"], bid)
                today = self._today()
                conn.execute(
                    "INSERT INTO user_book (StudentId, BookId, BorrowTime, BorrowState, BookingState) "
                    "VALUES (?, ?, ?, 1, 0)",
                    (sid, bid, today.isoformat()),
                )
                conn.execute(
                    "UPDATE book SET NumCanBorrow = NumCanBorrow - 1, UpdateTime = CURRENT_TIMESTAMP WHERE BookId = ?",
                    (bid,),
                )
                title = book["BookName"]
        except BusinessRuleError as exc:
            return False, str(exc)
        except DatabaseError:
            return False, "Borrowing failed due to a database error. Please try again."
        due = today + timedelta(days=DEFAULT_LOAN_DAYS)
        log_operation("BORROW", get_current_actor(), f"student={sid} book={bid} borrowed")
        return True, f"Borrow successful! '{title}' ({bid}) borrowed on {today.isoformat()}, due {due.isoformat()}."

    def return_book(self, student_id, book_id):
        """Return one copy of a book and notify the next reserved user. Returns (success, message)."""
        notified = None
        try:
            sid, bid = self._check_inputs(student_id, book_id)
            with db_manager.transaction() as conn:
                self._require_user(conn, sid)
                loan = conn.execute(
                    "SELECT * FROM user_book WHERE StudentId = ? AND BookId = ? AND BorrowState = 1 "
                    "ORDER BY BorrowTime, Id LIMIT 1",
                    (sid, bid),
                ).fetchone()
                if loan is None:
                    raise BusinessRuleError("No active loan of this book was found for this student ID.")
                today = self._today()
                conn.execute(
                    "UPDATE user_book SET BorrowState = 0, ReturnTime = ?, UpdateTime = CURRENT_TIMESTAMP WHERE Id = ?",
                    (today.isoformat(), loan["Id"]),
                )
                conn.execute(
                    "UPDATE book SET NumCanBorrow = NumCanBorrow + 1, UpdateTime = CURRENT_TIMESTAMP WHERE BookId = ?",
                    (bid,),
                )
                next_res = conn.execute(
                    "SELECT StudentId FROM user_book WHERE BookId = ? AND BorrowState = 0 "
                    "AND BookingState > 0 AND ReturnTime IS NULL ORDER BY BookingState, Id LIMIT 1",
                    (bid,),
                ).fetchone()
                book = conn.execute("SELECT BookName FROM book WHERE BookId = ?", (bid,)).fetchone()
                title = book["BookName"]
                held_days = (today - _parse_day(loan["BorrowTime"])).days
                overdue = held_days > DEFAULT_LOAN_DAYS
                notified = next_res["StudentId"] if next_res else None
        except BusinessRuleError as exc:
            return False, str(exc)
        except DatabaseError:
            return False, "Return failed due to a database error. Please try again."
        message = f"Return successful! '{title}' ({bid}) returned on {today.isoformat()}."
        if overdue:
            message += f" The book was returned overdue (held for {held_days} days)."
        if notified:
            message += f" Reserved user {notified} is first in the queue and has been notified."
            log_operation("NOTIFY_RESERVATION", get_current_actor(), f"Notified {notified} for book {bid}")
        log_operation("RETURN", get_current_actor(), f"student={sid} book={bid} returned")
        return True, message

    def reserve_book(self, student_id, book_id):
        """Join the reservation queue for an out-of-stock book. Returns (success, message)."""
        try:
            sid, bid = self._check_inputs(student_id, book_id)
            with db_manager.transaction() as conn:
                self._require_user(conn, sid)
                book = self._require_book(conn, bid)
                if book["NumCanBorrow"] > 0:
                    raise BusinessRuleError("The book is currently available. Please borrow it directly.")
                existing = self._find_reservation(conn, sid, bid)
                if existing is not None:
                    raise BusinessRuleError(
                        f"You are already in the reservation queue for this book (position {existing['BookingState']})."
                    )
                if book["NumBookinged"] >= book["NumStorage"]:
                    raise BusinessRuleError("The reservation queue for this book is full.")
                position = book["NumBookinged"] + 1
                conn.execute(
                    "INSERT INTO user_book (StudentId, BookId, BorrowTime, BorrowState, BookingState) "
                    "VALUES (?, ?, ?, 0, ?)",
                    (sid, bid, self._today().isoformat(), position),
                )
                conn.execute(
                    "UPDATE book SET NumBookinged = NumBookinged + 1, UpdateTime = CURRENT_TIMESTAMP WHERE BookId = ?",
                    (bid,),
                )
                title = book["BookName"]
        except BusinessRuleError as exc:
            return False, str(exc)
        except DatabaseError:
            return False, "Reservation failed due to a database error. Please try again."
        log_operation("RESERVE", get_current_actor(), f"student={sid} book={bid} queue={position}")
        return True, f"Reservation successful! You are number {position} in the queue for '{title}'."

    def cancel_reservation(self, student_id, book_id):
        """Remove a user's reservation from the queue. Returns (success, message)."""
        try:
            sid, bid = self._check_inputs(student_id, book_id)
            with db_manager.transaction() as conn:
                reservation = self._find_reservation(conn, sid, bid)
                if reservation is None:
                    raise BusinessRuleError("No reservation for this book was found for this student ID.")
                self._remove_reservation(conn, reservation["Id"], bid)
        except BusinessRuleError as exc:
            return False, str(exc)
        except DatabaseError:
            return False, "Cancellation failed due to a database error."
        log_operation("CANCEL_RESERVATION", get_current_actor(), f"student={sid} book={bid} cancelled")
        return True, "Reservation cancelled. The queue has been updated."

    def get_user_history(self, student_id):
        """Return {'borrowed': [...], 'reservations': [...], 'history': [...]} for a student."""
        sid = (student_id or "").strip()
        rows = db_manager.execute_query(
            "SELECT u.Id, u.BookId, b.BookName, u.BorrowTime, u.ReturnTime, u.BorrowState, u.BookingState "
            "FROM user_book u LEFT JOIN book b ON b.BookId = u.BookId "
            "WHERE u.StudentId = ? ORDER BY u.BorrowTime DESC, u.Id DESC",
            (sid,),
        )
        today = self._today()
        result = {"borrowed": [], "reservations": [], "history": []}
        for row in rows:
            if row["ReturnTime"] is not None:
                result["history"].append(row)
            elif int(row["BorrowState"] or 0) == 1:
                due = due_date_for(row["BorrowTime"])
                row["DueDate"] = due.isoformat()
                row["Overdue"] = today > due
                result["borrowed"].append(row)
            elif int(row["BookingState"] or 0) > 0:
                row["QueuePosition"] = row["BookingState"]
                result["reservations"].append(row)
        result["reservations"].sort(key=lambda r: r["QueuePosition"])
        return result

    def get_active_loans(self):
        return db_manager.execute_query(
            "SELECT u.StudentId, u.BookId, b.BookName, u.BorrowTime FROM user_book u "
            "JOIN book b ON b.BookId = u.BookId WHERE u.BorrowState = 1 ORDER BY u.BorrowTime, u.Id"
        )

    def get_book_status(self, book_id):
        """Return detailed circulation status for one book, or None if it does not exist."""
        bid = (book_id or "").strip()
        books = db_manager.execute_query("SELECT * FROM book WHERE BookId = ?", (bid,))
        if not books:
            return None
        loans = db_manager.execute_query(
            "SELECT StudentId, BorrowTime FROM user_book WHERE BookId = ? AND BorrowState = 1 ORDER BY BorrowTime, Id",
            (bid,),
        )
        reservations = db_manager.execute_query(
            "SELECT StudentId, BookingState AS QueuePosition FROM user_book WHERE BookId = ? "
            "AND BorrowState = 0 AND BookingState > 0 AND ReturnTime IS NULL ORDER BY BookingState",
            (bid,),
        )
        returned = db_manager.execute_query(
            "SELECT COUNT(*) AS total FROM user_book WHERE BookId = ? AND ReturnTime IS NOT NULL", (bid,)
        )[0]["total"]
        return {"book": books[0], "loans": loans, "reservations": reservations, "returned_count": returned}


borrow_service = BorrowService()
