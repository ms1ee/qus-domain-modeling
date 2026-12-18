"""Circulation: borrowing, returning, reservations, and circulation queries."""
from datetime import date, timedelta

from config import settings
from models.entities import CirculationRecord
from utils.database import db_manager, DatabaseError
from utils.logger import log_operation, log_system_event, log_error
from utils.validators import validator


class BorrowService:
    """Implements borrow, return, and reservation rules inside database transactions."""

    @staticmethod
    def get_borrow_limit(is_admin) -> int:
        return settings.BORROW_LIMITS["admin" if is_admin else "user"]

    @staticmethod
    def _clean(value) -> str:
        return "" if value is None else str(value).strip()

    @staticmethod
    def _remove_reservation(conn, student_id, book_id, position):
        """Remove a queued reservation and shift later queue positions forward."""
        db_manager.tx_update(conn, "UPDATE user_book SET BookingState = 0 WHERE StudentId = ? AND BookId = ?",
                             (student_id, book_id))
        db_manager.tx_update(conn, "UPDATE user_book SET BookingState = BookingState - 1 "
                                   "WHERE BookId = ? AND BookingState > ?", (book_id, position))
        db_manager.tx_update(conn, "UPDATE book SET NumBookinged = CASE WHEN NumBookinged > 0 "
                                   "THEN NumBookinged - 1 ELSE 0 END WHERE BookId = ?", (book_id,))

    def borrow_book(self, student_id, book_id):
        sid, bid = self._clean(student_id), self._clean(book_id)
        ok, error = validator.validate_student_id(sid)
        if not ok:
            return False, f"Identity verification failed: {error}"
        ok, error = validator.validate_book_id(bid)
        if not ok:
            return False, error
        today = date.today()
        try:
            with db_manager.transaction() as conn:
                users = db_manager.tx_query(conn, "SELECT StudentId, IsAdmin FROM user WHERE StudentId = ?", (sid,))
                if not users:
                    return False, "Identity verification failed: this student ID is not registered."
                is_admin = int(users[0]["IsAdmin"] or 0) == 1
                books = db_manager.tx_query(conn, "SELECT BookName, NumCanBorrow FROM book WHERE BookId = ?", (bid,))
                if not books:
                    return False, f"Book ID '{bid}' does not exist."
                book_name = books[0]["BookName"]
                available = int(books[0]["NumCanBorrow"] or 0)
                if db_manager.tx_query(conn, "SELECT BookId FROM user_book WHERE StudentId = ? AND BookId = ? "
                                             "AND BorrowState = 1", (sid, bid)):
                    return False, f"Duplicate borrow: you already have '{book_name}' on loan."
                current = db_manager.tx_query(conn, "SELECT COUNT(*) AS total FROM user_book "
                                                    "WHERE StudentId = ? AND BorrowState = 1", (sid,))[0]["total"]
                limit = self.get_borrow_limit(is_admin)
                if current >= limit:
                    return False, (f"Borrowing limit reached: you may hold at most {limit} books "
                                   f"(currently {current}). Return a book first.")
                if available <= 0:
                    return False, f"'{book_name}' is out of stock. You can reserve it to join the queue."
                db_manager.tx_update(conn, "UPDATE book SET NumCanBorrow = NumCanBorrow - 1 "
                                           "WHERE BookId = ? AND NumCanBorrow > 0", (bid,))
                existing = db_manager.tx_query(conn, "SELECT BookingState FROM user_book "
                                                     "WHERE StudentId = ? AND BookId = ?", (sid, bid))
                if existing:
                    position = int(existing[0]["BookingState"] or 0)
                    if position > 0:
                        self._remove_reservation(conn, sid, bid, position)
                    db_manager.tx_update(conn, "UPDATE user_book SET BorrowState = 1, BookingState = 0, "
                                               "BorrowTime = ?, ReturnTime = NULL WHERE StudentId = ? AND BookId = ?",
                                         (today.isoformat(), sid, bid))
                else:
                    db_manager.tx_update(conn, "INSERT INTO user_book (StudentId, BookId, BorrowTime, ReturnTime, "
                                               "BorrowState, BookingState) VALUES (?, ?, ?, NULL, 1, 0)",
                                         (sid, bid, today.isoformat()))
        except DatabaseError as exc:
            return False, f"Borrow failed: {exc}"
        due = today + timedelta(days=settings.LOAN_PERIOD_DAYS)
        log_operation("borrow", sid, f"Borrowed {bid}, due {due.isoformat()}")
        return True, (f"Borrow successful! '{book_name}' (ID: {bid}) borrowed on {today.isoformat()}. "
                      f"Due date: {due.isoformat()}. Copies remaining: {available - 1}.")

    def return_book(self, student_id, book_id):
        sid, bid = self._clean(student_id), self._clean(book_id)
        today = date.today()
        try:
            with db_manager.transaction() as conn:
                loans = db_manager.tx_query(conn, "SELECT BorrowTime FROM user_book WHERE StudentId = ? "
                                                  "AND BookId = ? AND BorrowState = 1", (sid, bid))
                if not loans:
                    return False, "No active loan was found for this student and book."
                db_manager.tx_update(conn, "UPDATE user_book SET BorrowState = 0, ReturnTime = ? "
                                           "WHERE StudentId = ? AND BookId = ? AND BorrowState = 1",
                                     (today.isoformat(), sid, bid))
                db_manager.tx_update(conn, "UPDATE book SET NumCanBorrow = CASE WHEN NumCanBorrow + 1 > NumStorage "
                                           "THEN NumStorage ELSE NumCanBorrow + 1 END WHERE BookId = ?", (bid,))
                book = db_manager.tx_query(conn, "SELECT BookName FROM book WHERE BookId = ?", (bid,))
                next_reader = db_manager.tx_query(conn, "SELECT StudentId FROM user_book WHERE BookId = ? "
                                                        "AND BookingState > 0 ORDER BY BookingState LIMIT 1", (bid,))
                book_name = book[0]["BookName"] if book else bid
                late_days = 0
                try:
                    due = date.fromisoformat(str(loans[0]["BorrowTime"])[:10]) + timedelta(days=settings.LOAN_PERIOD_DAYS)
                    late_days = max((today - due).days, 0)
                except ValueError:
                    pass
        except DatabaseError as exc:
            return False, f"Return failed: {exc}"
        message = f"Return successful! '{book_name}' (ID: {bid}) returned on {today.isoformat()}."
        if late_days:
            message += f" The book was {late_days} day(s) overdue."
        if next_reader:
            queued = next_reader[0]["StudentId"]
            message += f" Notice: the next reader in the reservation queue is student {queued}."
            log_system_event("reservation_notice", f"Book {bid} is available for student {queued}")
        log_operation("return", sid, f"Returned {bid}")
        return True, message

    def reserve_book(self, student_id, book_id):
        sid, bid = self._clean(student_id), self._clean(book_id)
        ok, error = validator.validate_student_id(sid)
        if not ok:
            return False, f"Identity verification failed: {error}"
        ok, error = validator.validate_book_id(bid)
        if not ok:
            return False, error
        today = date.today().isoformat()
        try:
            with db_manager.transaction() as conn:
                if not db_manager.tx_query(conn, "SELECT StudentId FROM user WHERE StudentId = ?", (sid,)):
                    return False, "Identity verification failed: this student ID is not registered."
                books = db_manager.tx_query(conn, "SELECT BookName, NumStorage, NumCanBorrow, NumBookinged "
                                                  "FROM book WHERE BookId = ?", (bid,))
                if not books:
                    return False, f"Book ID '{bid}' does not exist."
                book = books[0]
                if db_manager.tx_query(conn, "SELECT BookId FROM user_book WHERE StudentId = ? AND BookId = ? "
                                             "AND BorrowState = 1", (sid, bid)):
                    return False, "You already have this book on loan."
                if int(book["NumCanBorrow"] or 0) > 0:
                    return False, "Copies are available now. Please borrow the book instead of reserving it."
                queued = int(book["NumBookinged"] or 0)
                if queued >= int(book["NumStorage"] or 0):
                    return False, "The reservation queue is full for this book."
                existing = db_manager.tx_query(conn, "SELECT BookingState FROM user_book WHERE StudentId = ? "
                                                     "AND BookId = ?", (sid, bid))
                if existing and int(existing[0]["BookingState"] or 0) > 0:
                    return False, (f"You are already in the reservation queue at position "
                                   f"{existing[0]['BookingState']}.")
                position = queued + 1
                if existing:
                    db_manager.tx_update(conn, "UPDATE user_book SET BookingState = ?, BorrowState = 0 "
                                               "WHERE StudentId = ? AND BookId = ?", (position, sid, bid))
                else:
                    db_manager.tx_update(conn, "INSERT INTO user_book (StudentId, BookId, BorrowTime, ReturnTime, "
                                               "BorrowState, BookingState) VALUES (?, ?, ?, NULL, 0, ?)",
                                         (sid, bid, today, position))
                db_manager.tx_update(conn, "UPDATE book SET NumBookinged = NumBookinged + 1 WHERE BookId = ?", (bid,))
                book_name = book["BookName"]
        except DatabaseError as exc:
            return False, f"Reservation failed: {exc}"
        log_operation("reserve", sid, f"Reserved {bid} at queue {position}")
        return True, (f"Reservation successful! You are number {position} in the queue for "
                      f"'{book_name}' (ID: {bid}). Your queue number is {position}.")

    def cancel_reservation(self, student_id, book_id):
        sid, bid = self._clean(student_id), self._clean(book_id)
        try:
            with db_manager.transaction() as conn:
                rows = db_manager.tx_query(conn, "SELECT BookingState FROM user_book WHERE StudentId = ? "
                                                 "AND BookId = ? AND BookingState > 0", (sid, bid))
                if not rows:
                    return False, "You do not have an active reservation for this book."
                self._remove_reservation(conn, sid, bid, int(rows[0]["BookingState"]))
        except DatabaseError as exc:
            return False, f"Cancellation failed: {exc}"
        log_operation("cancel_reservation", sid, f"Cancelled reservation for {bid}")
        return True, "Your reservation has been cancelled."

    # ----- queries ---------------------------------------------------------
    @staticmethod
    def _query_records(where_sql, params=(), order_sql="ur.BorrowTime DESC") -> list:
        rows = db_manager.execute_query(
            "SELECT ur.StudentId, ur.BookId, ur.BorrowTime, ur.ReturnTime, ur.BorrowState, ur.BookingState, "
            "ur.CreateTime, ur.UpdateTime, b.BookName AS BookName "
            "FROM user_book ur LEFT JOIN book b ON b.BookId = ur.BookId "
            f"WHERE {where_sql} ORDER BY {order_sql}",
            tuple(params),
        )
        return [CirculationRecord.from_row(row) for row in rows]

    def get_user_circulation(self, student_id) -> dict:
        sid = self._clean(student_id)
        return {
            "borrowed": self._query_records("ur.StudentId = ? AND ur.BorrowState = 1", (sid,)),
            "reservations": self._query_records("ur.StudentId = ? AND ur.BookingState > 0", (sid,),
                                                "ur.BookingState ASC"),
            "history": self._query_records("ur.StudentId = ? AND ur.BorrowState = 0 AND ur.BookingState = 0 "
                                           "AND ur.ReturnTime IS NOT NULL", (sid,)),
        }

    def get_book_circulation(self, book_id) -> list:
        return self._query_records("ur.BookId = ? AND (ur.BorrowState = 1 OR ur.BookingState > 0)",
                                   (self._clean(book_id),), "ur.BookingState ASC, ur.BorrowTime ASC")

    def get_records(self, mode="all") -> list:
        """mode: 'all', 'active', 'overdue', or 'reserved'."""
        if mode == "active":
            return self._query_records("ur.BorrowState = 1")
        if mode == "overdue":
            cutoff = (date.today() - timedelta(days=settings.LOAN_PERIOD_DAYS)).isoformat()
            return self._query_records("ur.BorrowState = 1 AND ur.BorrowTime < ?", (cutoff,))
        if mode == "reserved":
            return self._query_records("ur.BookingState > 0", (), "ur.BookId ASC, ur.BookingState ASC")
        if mode == "all":
            return self._query_records("1 = 1")
        raise ValueError("Unknown record mode.")

    def count_active_loans(self) -> int:
        return db_manager.execute_query(
            "SELECT COUNT(*) AS total FROM user_book WHERE BorrowState = 1")[0]["total"]

    def count_active_reservations(self) -> int:
        return db_manager.execute_query(
            "SELECT COUNT(*) AS total FROM user_book WHERE BookingState > 0")[0]["total"]


borrow_service = BorrowService()
