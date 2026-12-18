"""Circulation services: borrowing, returning, reservation queues and user records."""
import datetime

from config.settings import BORROW_LIMITS, LOAN_PERIOD_DAYS
from services.auth_service import auth_service
from utils.database import DatabaseError, db_manager, fetch_all, run
from utils.logger import log_operation, log_system_event
from utils.validators import clean_text, validator


def _today():
    return datetime.date.today().isoformat()


def _due_date(borrow_time):
    try:
        start = datetime.datetime.strptime(str(borrow_time), "%Y-%m-%d").date()
    except ValueError:
        return None
    return (start + datetime.timedelta(days=LOAN_PERIOD_DAYS)).isoformat()


def _is_overdue(borrow_time):
    due = _due_date(borrow_time)
    return due is not None and due < _today()


class BorrowService:
    """Implements borrow, return and reservation business rules."""

    # ----- helpers -------------------------------------------------------
    @staticmethod
    def _check_login(student_id):
        user = auth_service.current_user
        if user is None:
            return False, "Authentication required: please log in before using circulation functions."
        if student_id != user["StudentId"]:
            return False, "You can only perform circulation actions on your own account."
        return True, ""

    @staticmethod
    def _current_record(conn, student_id, book_id):
        rows = fetch_all(
            conn,
            "SELECT * FROM user_book WHERE StudentId = ? AND BookId = ?",
            (student_id, book_id),
        )
        return rows[0] if rows else None

    @staticmethod
    def _record_loan(conn, student_id, book_id, borrow_date):
        run(
            conn,
            "INSERT INTO loan_history (StudentId, BookId, BorrowTime, ReturnTime) VALUES (?, ?, ?, NULL)",
            (student_id, book_id, borrow_date),
        )

    @staticmethod
    def _remove_from_queue(conn, book_id, position):
        """Remove a reservation at the given position and shift the rest of the queue forward."""
        run(
            conn,
            "UPDATE user_book SET BookingState = BookingState - 1, UpdateTime = CURRENT_TIMESTAMP "
            "WHERE BookId = ? AND BookingState > ?",
            (book_id, position),
        )
        run(
            conn,
            "UPDATE book SET NumBookinged = NumBookinged - 1, UpdateTime = CURRENT_TIMESTAMP WHERE BookId = ?",
            (book_id,),
        )

    def _assign_next_reservation(self, conn, book_id, borrow_date):
        """Give a copy to the first user in the reservation queue, if any copy is free."""
        books = fetch_all(conn, "SELECT NumCanBorrow, NumBookinged FROM book WHERE BookId = ?", (book_id,))
        if not books or books[0]["NumBookinged"] <= 0 or books[0]["NumCanBorrow"] <= 0:
            return None
        head = fetch_all(
            conn,
            "SELECT StudentId, BookingState FROM user_book WHERE BookId = ? AND BorrowState = 0 "
            "AND BookingState > 0 ORDER BY BookingState ASC LIMIT 1",
            (book_id,),
        )
        if not head:
            return None
        student_id = head[0]["StudentId"]
        position = head[0]["BookingState"]
        self._remove_from_queue(conn, book_id, position)
        run(
            conn,
            "UPDATE user_book SET BorrowState = 1, BorrowTime = ?, ReturnTime = NULL, BookingState = 0, "
            "UpdateTime = CURRENT_TIMESTAMP WHERE StudentId = ? AND BookId = ?",
            (borrow_date, student_id, book_id),
        )
        run(
            conn,
            "UPDATE book SET NumCanBorrow = NumCanBorrow - 1, UpdateTime = CURRENT_TIMESTAMP WHERE BookId = ?",
            (book_id,),
        )
        self._record_loan(conn, student_id, book_id, borrow_date)
        log_system_event(
            "RESERVATION_FULFILLED",
            f"Book {book_id} assigned to {student_id} from queue position {position}",
        )
        return student_id

    # ----- public operations --------------------------------------------
    def borrow_book(self, student_id, book_id):
        """Borrow a book for the logged-in user. Returns (success, message)."""
        sid = clean_text(student_id)
        bid = clean_text(book_id)
        ok, msg = self._check_login(sid)
        if not ok:
            log_operation("BORROW_DENIED", sid or "anonymous", msg)
            return False, msg
        ok, msg = validator.validate_book_id(bid)
        if not ok:
            return False, msg
        today = _today()
        try:
            with db_manager.transaction() as conn:
                users = fetch_all(conn, "SELECT StudentId, IsAdmin FROM user WHERE StudentId = ?", (sid,))
                if not users:
                    return False, "Your user account was not found."
                books = fetch_all(conn, "SELECT BookName, NumCanBorrow FROM book WHERE BookId = ?", (bid,))
                if not books:
                    return False, f"Book {bid} was not found."
                book = books[0]
                title = book["BookName"]
                current = self._current_record(conn, sid, bid)
                if current is not None and current["BorrowState"] == 1:
                    return False, f"You have already borrowed '{title}'. The same book cannot be borrowed twice."
                if book["NumCanBorrow"] <= 0:
                    return False, f"Insufficient stock: '{title}' has no available copies. You may reserve it instead."
                role = "admin" if int(users[0]["IsAdmin"] or 0) == 1 else "user"
                limit = BORROW_LIMITS[role]
                active = fetch_all(
                    conn,
                    "SELECT COUNT(*) AS cnt FROM user_book WHERE StudentId = ? AND BorrowState = 1",
                    (sid,),
                )[0]["cnt"]
                if active >= limit:
                    return False, (
                        f"Borrowing limit reached: {role} accounts may hold up to {limit} books. "
                        "Return a book before borrowing another."
                    )
                if current is not None and current["BookingState"] > 0:
                    self._remove_from_queue(conn, bid, current["BookingState"])
                run(
                    conn,
                    "UPDATE book SET NumCanBorrow = NumCanBorrow - 1, UpdateTime = CURRENT_TIMESTAMP "
                    "WHERE BookId = ?",
                    (bid,),
                )
                if current is not None:
                    run(
                        conn,
                        "UPDATE user_book SET BorrowTime = ?, ReturnTime = NULL, BorrowState = 1, "
                        "BookingState = 0, UpdateTime = CURRENT_TIMESTAMP WHERE StudentId = ? AND BookId = ?",
                        (today, sid, bid),
                    )
                else:
                    run(
                        conn,
                        "INSERT INTO user_book (StudentId, BookId, BorrowTime, ReturnTime, BorrowState, BookingState) "
                        "VALUES (?, ?, ?, NULL, 1, 0)",
                        (sid, bid, today),
                    )
                self._record_loan(conn, sid, bid, today)
        except DatabaseError:
            return False, "Borrowing failed because of a database error. No changes were made."
        log_operation("BOOK_BORROW", sid, f"Borrowed book {bid}")
        return True, (
            f"Borrowed '{title}' ({bid}) successfully. Borrow date: {today}, "
            f"due date: {_due_date(today)}."
        )

    def return_book(self, student_id, book_id):
        """Return a borrowed book for the logged-in user. Returns (success, message)."""
        sid = clean_text(student_id)
        bid = clean_text(book_id)
        ok, msg = self._check_login(sid)
        if not ok:
            log_operation("RETURN_DENIED", sid or "anonymous", msg)
            return False, msg
        ok, msg = validator.validate_book_id(bid)
        if not ok:
            return False, msg
        today = _today()
        try:
            with db_manager.transaction() as conn:
                current = self._current_record(conn, sid, bid)
                if current is None or current["BorrowState"] != 1:
                    return False, f"You have not borrowed book {bid}."
                books = fetch_all(conn, "SELECT BookName FROM book WHERE BookId = ?", (bid,))
                title = books[0]["BookName"] if books else bid
                run(
                    conn,
                    "UPDATE user_book SET BorrowState = 0, ReturnTime = ?, UpdateTime = CURRENT_TIMESTAMP "
                    "WHERE StudentId = ? AND BookId = ?",
                    (today, sid, bid),
                )
                run(
                    conn,
                    "UPDATE loan_history SET ReturnTime = ? WHERE LoanId = ("
                    "SELECT LoanId FROM loan_history WHERE StudentId = ? AND BookId = ? "
                    "AND ReturnTime IS NULL ORDER BY LoanId DESC LIMIT 1)",
                    (today, sid, bid),
                )
                run(
                    conn,
                    "UPDATE book SET NumCanBorrow = NumCanBorrow + 1, UpdateTime = CURRENT_TIMESTAMP "
                    "WHERE BookId = ?",
                    (bid,),
                )
                next_user = self._assign_next_reservation(conn, bid, today)
        except DatabaseError:
            return False, "Return failed because of a database error. No changes were made."
        message = f"Returned '{title}' ({bid}) successfully on {today}."
        if next_user:
            message += f" The returned copy was assigned to the next reservation holder ({next_user})."
        log_operation("BOOK_RETURN", sid, f"Returned book {bid}")
        return True, message

    def reserve_book(self, student_id, book_id):
        """Join the reservation queue for an out-of-stock book. Returns (success, message)."""
        sid = clean_text(student_id)
        bid = clean_text(book_id)
        ok, msg = self._check_login(sid)
        if not ok:
            log_operation("RESERVE_DENIED", sid or "anonymous", msg)
            return False, msg
        ok, msg = validator.validate_book_id(bid)
        if not ok:
            return False, msg
        today = _today()
        try:
            with db_manager.transaction() as conn:
                users = fetch_all(conn, "SELECT StudentId FROM user WHERE StudentId = ?", (sid,))
                if not users:
                    return False, "Your user account was not found."
                books = fetch_all(
                    conn,
                    "SELECT BookName, NumStorage, NumCanBorrow, NumBookinged FROM book WHERE BookId = ?",
                    (bid,),
                )
                if not books:
                    return False, f"Book {bid} was not found."
                book = books[0]
                title = book["BookName"]
                current = self._current_record(conn, sid, bid)
                if current is not None and current["BorrowState"] == 1:
                    return False, f"You have already borrowed '{title}'. A reservation is not needed."
                if current is not None and current["BookingState"] > 0:
                    return False, (
                        f"You are already in the reservation queue for '{title}' "
                        f"at position {current['BookingState']}."
                    )
                if book["NumCanBorrow"] > 0:
                    return False, f"'{title}' is currently available. Please borrow it directly."
                if book["NumBookinged"] >= book["NumStorage"]:
                    return False, f"The reservation queue for '{title}' is full."
                position = book["NumBookinged"] + 1
                run(
                    conn,
                    "UPDATE book SET NumBookinged = NumBookinged + 1, UpdateTime = CURRENT_TIMESTAMP "
                    "WHERE BookId = ?",
                    (bid,),
                )
                if current is not None:
                    run(
                        conn,
                        "UPDATE user_book SET BorrowTime = ?, ReturnTime = NULL, BorrowState = 0, "
                        "BookingState = ?, UpdateTime = CURRENT_TIMESTAMP WHERE StudentId = ? AND BookId = ?",
                        (today, position, sid, bid),
                    )
                else:
                    run(
                        conn,
                        "INSERT INTO user_book (StudentId, BookId, BorrowTime, ReturnTime, BorrowState, BookingState) "
                        "VALUES (?, ?, ?, NULL, 0, ?)",
                        (sid, bid, today, position),
                    )
        except DatabaseError:
            return False, "Reservation failed because of a database error. No changes were made."
        log_operation("BOOK_RESERVE", sid, f"Reserved book {bid} at queue position {position}")
        return True, f"Reservation successful for '{title}'. Your queue number is {position}."

    def get_user_records(self, student_id):
        """Return current loans, reservations and past records for a user."""
        sid = clean_text(student_id)
        empty = {"borrowed": [], "reserved": [], "past": []}
        try:
            borrowed = db_manager.execute_query(
                "SELECT ub.BookId, b.BookName, ub.BorrowTime FROM user_book ub "
                "JOIN book b ON b.BookId = ub.BookId "
                "WHERE ub.StudentId = ? AND ub.BorrowState = 1 ORDER BY ub.BorrowTime",
                (sid,),
            )
            reserved = db_manager.execute_query(
                "SELECT ub.BookId, b.BookName, ub.BookingState AS QueueNumber FROM user_book ub "
                "JOIN book b ON b.BookId = ub.BookId "
                "WHERE ub.StudentId = ? AND ub.BookingState > 0 AND ub.BorrowState = 0 "
                "ORDER BY ub.BookId",
                (sid,),
            )
            history = db_manager.execute_query(
                "SELECT h.BookId, COALESCE(b.BookName, h.BookId) AS BookName, h.BorrowTime, h.ReturnTime "
                "FROM loan_history h LEFT JOIN book b ON b.BookId = h.BookId "
                "WHERE h.StudentId = ? ORDER BY h.LoanId DESC",
                (sid,),
            )
        except DatabaseError:
            return empty
        for row in borrowed:
            row["DueDate"] = _due_date(row["BorrowTime"]) or "-"
            row["Overdue"] = "Yes" if _is_overdue(row["BorrowTime"]) else "No"
        past = [row for row in history if row["ReturnTime"]]
        return {"borrowed": borrowed, "reserved": reserved, "past": past}

    def get_active_loans(self):
        """Return all current loans across users, with overdue flags."""
        try:
            rows = db_manager.execute_query(
                "SELECT u.StudentId, u.Name, ub.BookId, b.BookName, ub.BorrowTime FROM user_book ub "
                "JOIN user u ON u.StudentId = ub.StudentId JOIN book b ON b.BookId = ub.BookId "
                "WHERE ub.BorrowState = 1 ORDER BY ub.BorrowTime"
            )
        except DatabaseError:
            return []
        for row in rows:
            row["DueDate"] = _due_date(row["BorrowTime"]) or "-"
            row["Overdue"] = "Yes" if _is_overdue(row["BorrowTime"]) else "No"
        return rows

    def get_reservation_queues(self):
        """Return all reservation queue entries ordered by book and queue position."""
        try:
            return db_manager.execute_query(
                "SELECT ub.BookId, b.BookName, ub.BookingState AS QueueNumber, ub.StudentId, u.Name "
                "FROM user_book ub JOIN book b ON b.BookId = ub.BookId "
                "JOIN user u ON u.StudentId = ub.StudentId "
                "WHERE ub.BookingState > 0 ORDER BY ub.BookId, ub.BookingState"
            )
        except DatabaseError:
            return []


borrow_service = BorrowService()
