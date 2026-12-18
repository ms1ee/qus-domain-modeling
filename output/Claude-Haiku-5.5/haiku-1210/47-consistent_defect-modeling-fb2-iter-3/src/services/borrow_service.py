"""Circulation service: borrowing, returning, reservations and history queries."""
from datetime import date, timedelta

from config.settings import (
    LOAN_PERIOD_DAYS,
    MAX_COPIES_PER_BOOK_PER_USER,
    MAX_RESERVATIONS_PER_BOOK,
)
from models.book import Book
from models.circulation import Circulation
from services.auth_service import auth_service, operator_id
from services.book_service import book_service
from services.user_service import user_service
from utils.database import DatabaseError, db_manager
from utils.logger import log_error, log_operation
from utils.validators import clean_text, validator


class BorrowService:
    """Borrow / return / reserve logic. Every state change runs in one transaction."""

    # ----- helpers ---------------------------------------------------
    @staticmethod
    def _pending_queue(conn, book_id):
        """Pending reservations for a book, in queue order."""
        return db_manager.fetch_all(
            conn,
            "SELECT Id, StudentId, BookingState FROM user_book "
            "WHERE BookId = ? AND BookingState > 0 AND BorrowState = 0 AND ReturnTime IS NULL "
            "ORDER BY BookingState, Id",
            (book_id,),
        )

    @staticmethod
    def _get_book(conn, book_id):
        rows = db_manager.fetch_all(conn, "SELECT * FROM book WHERE BookId = ?", (book_id,))
        return Book.from_row(rows[0]) if rows else None

    @staticmethod
    def _validate_ids(student_id, book_id):
        ok, msg = validator.validate_student_id(student_id)
        if not ok:
            return False, msg
        ok, msg = validator.validate_book_id(book_id)
        if not ok:
            return False, msg
        return True, ""

    @staticmethod
    def _run_transaction(func, *args):
        try:
            with db_manager.transaction() as conn:
                return func(conn, *args)
        except DatabaseError as exc:
            log_error("circulation", str(exc))
            return False, "The operation failed due to a database error. Please try again."

    # ----- borrowing -------------------------------------------------
    def borrow_book(self, student_id, book_id):
        """Borrow a book for a student. Returns (success, message).

        Identity verification: a user must be logged in, the student ID must belong
        to a registered user, and regular users may only borrow under their own ID.
        """
        sid = clean_text(student_id)
        bid = clean_text(book_id)

        current = auth_service.current_user
        if current is None:
            return False, "Access denied: please log in before borrowing books."
        if not current.is_administrator and sid != current.student_id:
            return False, "Access denied: you can only borrow books under your own student ID."

        ok, msg = self._validate_ids(sid, bid)
        if not ok:
            return False, msg
        user = user_service.get_user_by_id(sid)
        if user is None:
            return False, f"Student ID '{sid}' is not registered. Access denied; please register first."
        success, message = self._run_transaction(self._borrow_tx, sid, bid, user.borrow_limit)
        if success:
            log_operation("borrow book", sid, f"book_id={bid}")
        return success, message

    def _borrow_tx(self, conn, sid, bid, limit):
        book = self._get_book(conn, bid)
        if book is None:
            return False, f"Book ID '{bid}' not found."

        # Duplicate-copy check comes before the stock check so that a further borrow
        # of a title the user already holds is reported as "already borrowed by the current user".
        same_book = db_manager.fetch_all(
            conn,
            "SELECT COUNT(*) AS cnt FROM user_book WHERE StudentId = ? AND BookId = ? AND BorrowState = 1",
            (sid, bid),
        )[0]["cnt"]
        if same_book >= MAX_COPIES_PER_BOOK_PER_USER:
            return False, (f"'{book.book_name}' is already borrowed by the current user "
                           f"(already borrowed copies: {same_book} of "
                           f"{MAX_COPIES_PER_BOOK_PER_USER} allowed). "
                           "Return it before borrowing again.")
        out_of_stock = book.num_can_borrow <= 0 or book.num_storage <= 0
        if same_book >= 1 and out_of_stock:
            return False, (f"'{book.book_name}' is already borrowed by the current user "
                           f"(already borrowed copies: {same_book} of "
                           f"{MAX_COPIES_PER_BOOK_PER_USER} allowed), and no further copies are "
                           "available. Return it before borrowing again.")

        total = db_manager.fetch_all(
            conn,
            "SELECT COUNT(*) AS cnt FROM user_book WHERE StudentId = ? AND BorrowState = 1",
            (sid,),
        )[0]["cnt"]
        if total >= limit:
            return False, f"Borrowing limit reached: you may hold at most {limit} books at a time."

        if out_of_stock:
            return False, (f"Insufficient stock: '{book.book_name}' is currently out of stock. "
                           "You can reserve it instead.")

        queue = self._pending_queue(conn, bid)
        my_entry = next((entry for entry in queue if entry["StudentId"] == sid), None)
        if my_entry is None:
            if book.num_can_borrow <= len(queue):
                return False, (f"All available copies are held for the reservation queue "
                               f"({len(queue)} waiting). You can reserve it instead.")
        else:
            position = queue.index(my_entry) + 1
            if book.num_can_borrow < position:
                return False, (f"You are #{position} in the reservation queue, "
                               "but no copy is free for you yet.")

        today = date.today()
        db_manager.run(
            conn,
            "INSERT INTO user_book (StudentId, BookId, BorrowTime, BorrowState, BookingState) "
            "VALUES (?, ?, ?, 1, 0)",
            (sid, bid, today.isoformat()),
        )
        book_service.adjust_inventory(conn, bid, stock_delta=-1)
        if my_entry is not None:
            db_manager.run(conn, "DELETE FROM user_book WHERE Id = ?", (my_entry["Id"],))
            db_manager.run(
                conn,
                "UPDATE user_book SET BookingState = BookingState - 1 WHERE BookId = ? "
                "AND BookingState > ? AND BorrowState = 0 AND ReturnTime IS NULL",
                (bid, my_entry["BookingState"]),
            )
            book_service.adjust_inventory(conn, bid, booked_delta=-1)

        due = today + timedelta(days=LOAN_PERIOD_DAYS)
        return True, (f"Borrow successful! '{book.book_name}' (ID: {bid}) borrowed on "
                      f"{today.isoformat()}. Due date: {due.isoformat()} "
                      f"({LOAN_PERIOD_DAYS} days).")

    # ----- returning -------------------------------------------------
    def return_book(self, student_id, book_id):
        """Return a borrowed book. Returns (success, message)."""
        sid = clean_text(student_id)
        bid = clean_text(book_id)
        ok, msg = self._validate_ids(sid, bid)
        if not ok:
            return False, msg
        success, message = self._run_transaction(self._return_tx, sid, bid)
        if success:
            log_operation("return book", sid, f"book_id={bid}")
        return success, message

    def _return_tx(self, conn, sid, bid):
        loans = db_manager.fetch_all(
            conn,
            "SELECT Id, BorrowTime FROM user_book WHERE StudentId = ? AND BookId = ? "
            "AND BorrowState = 1 ORDER BY Id LIMIT 1",
            (sid, bid),
        )
        if not loans:
            return False, "No active loan of this book was found for this student ID."
        book = self._get_book(conn, bid)
        title = book.book_name if book else bid
        today = date.today()
        db_manager.run(
            conn,
            "UPDATE user_book SET ReturnTime = ?, BorrowState = 0 WHERE Id = ?",
            (today.isoformat(), loans[0]["Id"]),
        )
        book_service.adjust_inventory(conn, bid, stock_delta=1)

        message = f"Return successful! '{title}' returned on {today.isoformat()}."
        try:
            borrowed_on = date.fromisoformat(loans[0]["BorrowTime"])
            overdue_days = (today - borrowed_on - timedelta(days=LOAN_PERIOD_DAYS)).days
            if overdue_days > 0:
                message += f" Note: the book was returned {overdue_days} day(s) after the due date."
        except (TypeError, ValueError):
            pass

        queue = self._pending_queue(conn, bid)
        if queue:
            head = queue[0]["StudentId"]
            message += f" Reservation notice: student {head} is first in the queue and has been notified."
            log_operation("reservation notice", head, f"book_id={bid} is available again")
        return True, message

    # ----- reservations ----------------------------------------------
    def reserve_book(self, student_id, book_id):
        """Join the reservation queue for an unavailable book. Returns (success, message)."""
        sid = clean_text(student_id)
        bid = clean_text(book_id)
        ok, msg = self._validate_ids(sid, bid)
        if not ok:
            return False, msg
        if user_service.get_user_by_id(sid) is None:
            return False, f"Student ID '{sid}' is not registered. Please register first."
        success, message = self._run_transaction(self._reserve_tx, sid, bid)
        if success:
            log_operation("reserve book", sid, f"book_id={bid}")
        return success, message

    def _reserve_tx(self, conn, sid, bid):
        book = self._get_book(conn, bid)
        if book is None:
            return False, f"Book ID '{bid}' not found."
        queue = self._pending_queue(conn, bid)
        if any(entry["StudentId"] == sid for entry in queue):
            return False, f"You are already in the reservation queue for '{book.book_name}'."
        if book.num_can_borrow > len(queue):
            return False, (f"'{book.book_name}' is currently available. "
                           "Please borrow it directly instead of reserving it.")
        if len(queue) >= MAX_RESERVATIONS_PER_BOOK:
            return False, "The reservation queue for this book is full."
        position = len(queue) + 1
        db_manager.run(
            conn,
            "INSERT INTO user_book (StudentId, BookId, BorrowTime, BorrowState, BookingState) "
            "VALUES (?, ?, ?, 0, ?)",
            (sid, bid, date.today().isoformat(), position),
        )
        book_service.adjust_inventory(conn, bid, booked_delta=1)
        return True, (f"Reservation successful! You are #{position} in the queue for "
                      f"'{book.book_name}'.")

    def cancel_reservation(self, student_id, book_id):
        """Leave the reservation queue. Returns (success, message)."""
        sid = clean_text(student_id)
        bid = clean_text(book_id)
        ok, msg = self._validate_ids(sid, bid)
        if not ok:
            return False, msg
        success, message = self._run_transaction(self._cancel_tx, sid, bid)
        if success:
            log_operation("cancel reservation", sid, f"book_id={bid}")
        return success, message

    def _cancel_tx(self, conn, sid, bid):
        queue = self._pending_queue(conn, bid)
        entry = next((e for e in queue if e["StudentId"] == sid), None)
        if entry is None:
            return False, "You do not have a pending reservation for this book."
        db_manager.run(conn, "DELETE FROM user_book WHERE Id = ?", (entry["Id"],))
        db_manager.run(
            conn,
            "UPDATE user_book SET BookingState = BookingState - 1 WHERE BookId = ? "
            "AND BookingState > ? AND BorrowState = 0 AND ReturnTime IS NULL",
            (bid, entry["BookingState"]),
        )
        book_service.adjust_inventory(conn, bid, booked_delta=-1)
        return True, "Your reservation has been cancelled."

    # ----- queries ---------------------------------------------------
    def _query_circulation(self, where_sql, params=(), order_sql="ur.Id"):
        rows = db_manager.execute_query(
            "SELECT ur.*, b.BookName AS BookName FROM user_book ur "
            "LEFT JOIN book b ON b.BookId = ur.BookId "
            f"WHERE {where_sql} ORDER BY {order_sql}",
            params,
        )
        return [Circulation.from_row(row) for row in rows]

    def get_user_history(self, student_id):
        """Return {'current', 'reservations', 'history'} lists, or None if the user is unknown."""
        sid = clean_text(student_id)
        if user_service.get_user_by_id(sid) is None:
            return None
        try:
            records = self._query_circulation("ur.StudentId = ?", (sid,))
        except DatabaseError:
            return None
        return {
            "current": [c for c in records if c.borrow_state],
            "reservations": [c for c in records if c.is_reservation],
            "history": [c for c in records if not c.borrow_state and c.return_time],
        }

    def get_all_active_loans(self):
        try:
            return self._query_circulation("ur.BorrowState = 1", order_sql="ur.BorrowTime, ur.Id")
        except DatabaseError:
            return []

    def get_all_reservations(self):
        try:
            return self._query_circulation(
                "ur.BookingState > 0 AND ur.BorrowState = 0 AND ur.ReturnTime IS NULL",
                order_sql="ur.BookId, ur.BookingState",
            )
        except DatabaseError:
            return []

    def get_book_status(self, book_id):
        """Return details, active loans, reservation queue and totals for a book, or None."""
        bid = clean_text(book_id)
        book = book_service.get_book_by_id(bid)
        if book is None:
            return None
        try:
            loans = self._query_circulation("ur.BookId = ? AND ur.BorrowState = 1", (bid,))
            reservations = self._query_circulation(
                "ur.BookId = ? AND ur.BookingState > 0 AND ur.BorrowState = 0 AND ur.ReturnTime IS NULL",
                (bid,),
            )
            reservations.sort(key=lambda c: c.booking_state)
            total = db_manager.execute_query(
                "SELECT COUNT(*) AS cnt FROM user_book WHERE BookId = ? "
                "AND (BorrowState = 1 OR ReturnTime IS NOT NULL)",
                (bid,),
            )[0]["cnt"]
        except DatabaseError:
            return None
        return {
            "book": book,
            "active_loans": loans,
            "reservations": reservations,
            "total_circulations": total,
        }


borrow_service = BorrowService()
