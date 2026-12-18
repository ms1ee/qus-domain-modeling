"""Circulation operations: borrowing, returning, reserving and cancelling reservations."""
from datetime import date, timedelta

from config.settings import BORROW_LIMIT_ADMIN, BORROW_LIMIT_USER, LOAN_PERIOD_DAYS
from services.auth_service import auth_service
from services.circulation_service import parse_date
from utils.database import DatabaseError, db_manager, tx_query, tx_update
from utils.logger import log_operation, log_system_event

AUTH_MESSAGE = "Authentication required: please log in before using circulation functions."


def _clean(value):
    return "" if value is None else str(value).strip()


class BorrowService:
    @staticmethod
    def _is_authenticated(student_id):
        user = auth_service.current_user
        return user is not None and user["StudentId"] == student_id

    @staticmethod
    def _leave_queue(conn, student_id, book_id, position):
        """Remove a user's reservation from the queue and renumber the remaining users."""
        tx_update(conn, "UPDATE user_book SET BookingState = 0 WHERE StudentId = ? AND BookId = ?",
                  (student_id, book_id))
        tx_update(conn, "UPDATE user_book SET BookingState = BookingState - 1 "
                        "WHERE BookId = ? AND BookingState > ?", (book_id, position))
        tx_update(conn, "UPDATE book SET NumBookinged = NumBookinged - 1 "
                        "WHERE BookId = ? AND NumBookinged > 0", (book_id,))

    def borrow_book(self, student_id, book_id):
        """Borrow a book. Checks authentication, stock, duplicates and borrowing limits."""
        sid = _clean(student_id)
        bid = _clean(book_id)
        if not self._is_authenticated(sid):
            return False, AUTH_MESSAGE
        if not bid:
            return False, "Book ID cannot be empty."
        try:
            with db_manager.transaction() as conn:
                users = tx_query(conn, "SELECT IsAdmin FROM user WHERE StudentId = ?", (sid,))
                if not users:
                    return False, "Your user account could not be found."
                books = tx_query(conn, "SELECT BookName, NumCanBorrow FROM book WHERE BookId = ?", (bid,))
                if not books:
                    return False, f"No book found with ID '{bid}'."
                title = books[0]["BookName"]
                if int(books[0]["NumCanBorrow"] or 0) <= 0:
                    return False, f"'{title}' is out of stock. You can reserve it to join the queue."
                existing = tx_query(conn,
                                    "SELECT BorrowState, BookingState FROM user_book "
                                    "WHERE StudentId = ? AND BookId = ?", (sid, bid))
                record = existing[0] if existing else None
                if record is not None and int(record["BorrowState"] or 0) == 1:
                    return False, f"You have already borrowed '{title}'. The same book cannot be borrowed twice."
                limit = BORROW_LIMIT_ADMIN if int(users[0]["IsAdmin"] or 0) == 1 else BORROW_LIMIT_USER
                active = tx_query(conn,
                                  "SELECT COUNT(*) AS cnt FROM user_book WHERE StudentId = ? AND BorrowState = 1",
                                  (sid,))[0]["cnt"]
                if active >= limit:
                    return False, (f"Borrowing limit reached ({active}/{limit} books). "
                                   f"Return a book before borrowing another.")
                today = date.today()
                if record is not None:
                    tx_update(conn,
                              "UPDATE user_book SET BorrowTime = ?, ReturnTime = NULL, BorrowState = 1, "
                              "BookingState = 0, UpdateTime = CURRENT_TIMESTAMP "
                              "WHERE StudentId = ? AND BookId = ?", (today.isoformat(), sid, bid))
                    if int(record["BookingState"] or 0) > 0:
                        self._leave_queue(conn, sid, bid, int(record["BookingState"]))
                else:
                    tx_update(conn,
                              "INSERT INTO user_book (StudentId, BookId, BorrowTime, ReturnTime, "
                              "BorrowState, BookingState) VALUES (?, ?, ?, NULL, 1, 0)",
                              (sid, bid, today.isoformat()))
                tx_update(conn, "UPDATE book SET NumCanBorrow = NumCanBorrow - 1, "
                                "UpdateTime = CURRENT_TIMESTAMP WHERE BookId = ?", (bid,))
        except DatabaseError as exc:
            return False, str(exc)
        due = today + timedelta(days=LOAN_PERIOD_DAYS)
        log_operation("borrow book", sid, f"book={bid} due={due.isoformat()}")
        return True, (f"Borrow successful! '{title}' (ID: {bid}) borrowed on {today.isoformat()}. "
                      f"Due date: {due.isoformat()} ({LOAN_PERIOD_DAYS} days loan period).")

    def return_book(self, student_id, book_id):
        """Return a borrowed book, restoring stock and notifying the next reserver."""
        sid = _clean(student_id)
        bid = _clean(book_id)
        if not self._is_authenticated(sid):
            return False, AUTH_MESSAGE
        if not bid:
            return False, "Book ID cannot be empty."
        waiting = []
        try:
            with db_manager.transaction() as conn:
                records = tx_query(conn, "SELECT BorrowState, BorrowTime FROM user_book "
                                         "WHERE StudentId = ? AND BookId = ?", (sid, bid))
                if not records or int(records[0]["BorrowState"] or 0) != 1:
                    return False, "You have not borrowed this book, so it cannot be returned."
                books = tx_query(conn, "SELECT BookName FROM book WHERE BookId = ?", (bid,))
                title = books[0]["BookName"] if books else bid
                return_date = date.today()
                borrow_date = parse_date(records[0]["BorrowTime"]) or return_date
                if return_date < borrow_date:
                    return_date = borrow_date
                tx_update(conn, "UPDATE user_book SET BorrowState = 0, ReturnTime = ?, "
                                "UpdateTime = CURRENT_TIMESTAMP WHERE StudentId = ? AND BookId = ?",
                          (return_date.isoformat(), sid, bid))
                tx_update(conn, "UPDATE book SET NumCanBorrow = NumCanBorrow + 1, "
                                "UpdateTime = CURRENT_TIMESTAMP WHERE BookId = ?", (bid,))
                waiting = tx_query(conn, "SELECT StudentId FROM user_book WHERE BookId = ? "
                                         "AND BookingState > 0 ORDER BY BookingState ASC LIMIT 1", (bid,))
        except DatabaseError as exc:
            return False, str(exc)
        overdue_days = max(0, (return_date - borrow_date).days - LOAN_PERIOD_DAYS)
        log_operation("return book", sid, f"book={bid} returned on {return_date.isoformat()}")
        message = f"Return successful! '{title}' (ID: {bid}) has been returned."
        if overdue_days:
            message += f" The book was {overdue_days} day(s) overdue."
        if waiting:
            next_user = waiting[0]["StudentId"]
            log_system_event("reservation notice",
                             f"user {next_user} may now borrow book {bid} (first in queue)")
            message += f" The first user in the reservation queue (ID: {next_user}) has been notified."
        return True, message

    def reserve_book(self, student_id, book_id):
        """Join the reservation queue for a book that is currently out of stock."""
        sid = _clean(student_id)
        bid = _clean(book_id)
        if not self._is_authenticated(sid):
            return False, AUTH_MESSAGE
        if not bid:
            return False, "Book ID cannot be empty."
        try:
            with db_manager.transaction() as conn:
                books = tx_query(conn, "SELECT BookName, NumStorage, NumCanBorrow, NumBookinged "
                                       "FROM book WHERE BookId = ?", (bid,))
                if not books:
                    return False, f"No book found with ID '{bid}'."
                book = books[0]
                title = book["BookName"]
                if int(book["NumStorage"] or 0) == 0:
                    return False, f"'{title}' has no stock, so reservations are not possible."
                if int(book["NumCanBorrow"] or 0) > 0:
                    return False, f"'{title}' is available now. Please borrow it directly instead of reserving."
                existing = tx_query(conn, "SELECT BorrowState, BookingState FROM user_book "
                                          "WHERE StudentId = ? AND BookId = ?", (sid, bid))
                record = existing[0] if existing else None
                if record is not None and int(record["BorrowState"] or 0) == 1:
                    return False, f"You currently have '{title}' on loan and cannot reserve it."
                if record is not None and int(record["BookingState"] or 0) > 0:
                    return False, (f"You are already in the reservation queue for '{title}' "
                                   f"(queue number {record['BookingState']}).")
                if int(book["NumBookinged"] or 0) >= int(book["NumStorage"]):
                    return False, f"The reservation queue for '{title}' is full (maximum equals stock)."
                position = int(book["NumBookinged"] or 0) + 1
                today = date.today().isoformat()
                if record is not None:
                    tx_update(conn, "UPDATE user_book SET BorrowTime = ?, ReturnTime = NULL, BorrowState = 0, "
                                    "BookingState = ?, UpdateTime = CURRENT_TIMESTAMP "
                                    "WHERE StudentId = ? AND BookId = ?", (today, position, sid, bid))
                else:
                    tx_update(conn, "INSERT INTO user_book (StudentId, BookId, BorrowTime, ReturnTime, "
                                    "BorrowState, BookingState) VALUES (?, ?, ?, NULL, 0, ?)",
                              (sid, bid, today, position))
                tx_update(conn, "UPDATE book SET NumBookinged = NumBookinged + 1, "
                                "UpdateTime = CURRENT_TIMESTAMP WHERE BookId = ?", (bid,))
        except DatabaseError as exc:
            return False, str(exc)
        log_operation("reserve book", sid, f"book={bid} queue={position}")
        return True, (f"Reservation successful! You are queue number {position} for '{title}' (ID: {bid}). "
                      f"You will be notified when a copy is returned.")

    def cancel_reservation(self, student_id, book_id):
        """Cancel a reservation and renumber the queue."""
        sid = _clean(student_id)
        bid = _clean(book_id)
        if not self._is_authenticated(sid):
            return False, AUTH_MESSAGE
        try:
            with db_manager.transaction() as conn:
                rows = tx_query(conn, "SELECT BorrowState, BookingState, ReturnTime FROM user_book "
                                      "WHERE StudentId = ? AND BookId = ?", (sid, bid))
                if not rows or int(rows[0]["BookingState"] or 0) == 0:
                    return False, "You have no reservation for this book."
                if int(rows[0]["BorrowState"] or 0) == 1:
                    return False, "This book is on loan to you; it is not a reservation."
                self._leave_queue(conn, sid, bid, int(rows[0]["BookingState"]))
                tx_update(conn, "DELETE FROM user_book WHERE StudentId = ? AND BookId = ? "
                                "AND BorrowState = 0 AND ReturnTime IS NULL", (sid, bid))
        except DatabaseError as exc:
            return False, str(exc)
        log_operation("cancel reservation", sid, f"book={bid}")
        return True, f"Your reservation for book '{bid}' has been cancelled."


borrow_service = BorrowService()
