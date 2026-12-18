"""Circulation service: borrowing, returning, reservation queues and loan queries."""
from datetime import date, timedelta

from config import settings
from services.auth_service import auth_service
from utils.database import db_manager, tx_exec, tx_one
from utils.errors import BusinessError, DatabaseError
from utils.logger import log_error, log_operation, log_system_event
from utils.validators import validator


def _today_str():
    return date.today().isoformat()


def loan_due_info(borrow_time):
    """Return (due_date_str, status) for a loan that started on borrow_time."""
    try:
        borrowed = date.fromisoformat(str(borrow_time)[:10])
    except ValueError:
        return "-", "Unknown"
    due = borrowed + timedelta(days=settings.LOAN_PERIOD_DAYS)
    status = "Overdue" if date.today() > due else "Borrowed"
    return due.isoformat(), status


def _overdue_days(borrow_time, return_time):
    try:
        start = date.fromisoformat(str(borrow_time)[:10])
        end = date.fromisoformat(return_time)
    except ValueError:
        return 0
    return max((end - start).days - settings.LOAN_PERIOD_DAYS, 0)


def _actor():
    user = auth_service.current_user
    return user["StudentId"] if user else "anonymous"


class BorrowService:
    # ----- helpers ---------------------------------------------------------
    @staticmethod
    def _normalize(student_id, book_id):
        sid = (student_id or "").strip()
        bid = (book_id or "").strip()
        ok, error = validator.validate_student_id(sid)
        if not ok:
            raise BusinessError(error)
        ok, error = validator.validate_book_id(bid)
        if not ok:
            raise BusinessError(error)
        return sid, bid

    @staticmethod
    def _load_user(conn, student_id):
        user = tx_one(conn, "SELECT StudentId, Name, IsAdmin FROM user WHERE StudentId = ?", (student_id,))
        if user is None:
            raise BusinessError("Student ID not found. Please register before borrowing or reserving.")
        return user

    @staticmethod
    def _load_book(conn, book_id):
        book = tx_one(conn, "SELECT * FROM book WHERE BookId = ?", (book_id,))
        if book is None:
            raise BusinessError(f"Book ID '{book_id}' does not exist.")
        return book

    @staticmethod
    def _active_reservation(conn, student_id, book_id):
        return tx_one(conn,
                      "SELECT RecordId, BookingState FROM user_book WHERE StudentId = ? AND BookId = ? "
                      "AND BorrowState = 0 AND BookingState > 0", (student_id, book_id))

    @staticmethod
    def _shift_queue(conn, book_id, removed_position):
        """Remove one position from the queue: close the gap and decrement the reservation count."""
        tx_exec(conn,
                "UPDATE user_book SET BookingState = BookingState - 1, UpdateTime = CURRENT_TIMESTAMP "
                "WHERE BookId = ? AND BorrowState = 0 AND BookingState > ?", (book_id, removed_position))
        tx_exec(conn,
                "UPDATE book SET NumBookinged = NumBookinged - 1, UpdateTime = CURRENT_TIMESTAMP "
                "WHERE BookId = ?", (book_id,))

    # ----- borrowing -------------------------------------------------------
    def borrow_book(self, student_id, book_id):
        """Borrow one copy. Returns (success, message)."""
        try:
            sid, bid = self._normalize(student_id, book_id)
            with db_manager.transaction() as conn:
                user = self._load_user(conn, sid)
                book = self._load_book(conn, bid)

                limit = settings.BORROW_LIMIT_ADMIN if int(user["IsAdmin"] or 0) else settings.BORROW_LIMIT_USER
                active = tx_one(conn, "SELECT COUNT(*) AS c FROM user_book WHERE StudentId = ? AND BorrowState = 1",
                                (sid,))["c"]
                if active >= limit:
                    raise BusinessError(f"Borrowing limit reached: at most {limit} books at a time. "
                                        "Return a book before borrowing another.")

                same = tx_one(conn,
                              "SELECT COUNT(*) AS c FROM user_book WHERE StudentId = ? AND BookId = ? "
                              "AND BorrowState = 1", (sid, bid))["c"]
                if same >= settings.MAX_COPIES_PER_USER_BOOK:
                    raise BusinessError(f"This book is already borrowed by you ({same} copies; "
                                        f"maximum {settings.MAX_COPIES_PER_USER_BOOK} per user).")

                reservation = self._active_reservation(conn, sid, bid)
                available = int(book["NumCanBorrow"])
                if available <= 0:
                    raise BusinessError("Out of stock: no copies are available right now. "
                                        "You can reserve the book to join the queue.")
                ahead = reservation["BookingState"] - 1 if reservation else int(book["NumBookinged"])
                if available <= ahead:
                    raise BusinessError("All available copies are held for users ahead of you "
                                        "in the reservation queue.")

                today = _today_str()
                if reservation:
                    tx_exec(conn,
                            "UPDATE user_book SET BorrowState = 1, BookingState = 0, BorrowTime = ?, "
                            "ReturnTime = NULL, UpdateTime = CURRENT_TIMESTAMP WHERE RecordId = ?",
                            (today, reservation["RecordId"]))
                    self._shift_queue(conn, bid, reservation["BookingState"])
                else:
                    tx_exec(conn,
                            "INSERT INTO user_book (StudentId, BookId, BorrowTime, ReturnTime, BorrowState, "
                            "BookingState) VALUES (?, ?, ?, NULL, 1, 0)", (sid, bid, today))
                tx_exec(conn,
                        "UPDATE book SET NumCanBorrow = NumCanBorrow - 1, UpdateTime = CURRENT_TIMESTAMP "
                        "WHERE BookId = ?", (bid,))
                due, _ = loan_due_info(today)
            log_operation("BOOK_BORROW", sid, f"borrowed {bid} ('{book['BookName']}'), due {due}")
            return True, (f"Borrowed '{book['BookName']}' successfully. "
                          f"Borrow date: {today}, due date: {due}.")
        except BusinessError as exc:
            return False, str(exc)
        except DatabaseError:
            return False, "Borrowing failed because of a database error. Please try again later."

    # ----- returning -------------------------------------------------------
    def return_book(self, student_id, book_id):
        """Return one copy and notify the next reservation holder. Returns (success, message)."""
        try:
            sid, bid = self._normalize(student_id, book_id)
            with db_manager.transaction() as conn:
                self._load_user(conn, sid)
                book = self._load_book(conn, bid)
                loan = tx_one(conn,
                              "SELECT RecordId, BorrowTime FROM user_book WHERE StudentId = ? AND BookId = ? "
                              "AND BorrowState = 1 ORDER BY RecordId LIMIT 1", (sid, bid))
                if loan is None:
                    raise BusinessError("No active loan of this book was found for that student ID.")
                today = _today_str()
                tx_exec(conn,
                        "UPDATE user_book SET BorrowState = 0, ReturnTime = ?, UpdateTime = CURRENT_TIMESTAMP "
                        "WHERE RecordId = ?", (today, loan["RecordId"]))
                tx_exec(conn,
                        "UPDATE book SET NumCanBorrow = MIN(NumCanBorrow + 1, NumStorage), "
                        "UpdateTime = CURRENT_TIMESTAMP WHERE BookId = ?", (bid,))
                next_user = tx_one(conn,
                                   "SELECT StudentId FROM user_book WHERE BookId = ? AND BorrowState = 0 "
                                   "AND BookingState > 0 ORDER BY BookingState LIMIT 1", (bid,))

            late = _overdue_days(loan["BorrowTime"], today)
            message = f"Returned '{book['BookName']}' successfully on {today}."
            if late > 0:
                message += f" The book was returned {late} day(s) overdue."
            if next_user:
                waiting = next_user["StudentId"]
                message += f" Next in the reservation queue: {waiting} has been notified."
                log_system_event("RESERVATION_NOTIFY", f"book {bid} is available for user {waiting}")
            log_operation("BOOK_RETURN", sid, f"returned {bid} on {today}")
            return True, message
        except BusinessError as exc:
            return False, str(exc)
        except DatabaseError:
            return False, "Return failed because of a database error. Please try again later."

    # ----- reservations ----------------------------------------------------
    def reserve_book(self, student_id, book_id):
        """Join the reservation queue for an out-of-stock book. Returns (success, message)."""
        try:
            sid, bid = self._normalize(student_id, book_id)
            with db_manager.transaction() as conn:
                self._load_user(conn, sid)
                book = self._load_book(conn, bid)
                if int(book["NumStorage"]) == 0:
                    raise BusinessError("This book has no copies in the library and cannot be reserved.")
                if int(book["NumCanBorrow"]) > 0:
                    raise BusinessError("Copies are currently available. Please borrow the book directly "
                                        "instead of reserving it.")
                existing = self._active_reservation(conn, sid, bid)
                if existing:
                    raise BusinessError(f"You are already in the reservation queue "
                                        f"(queue number {existing['BookingState']}).")
                queued = int(book["NumBookinged"])
                if queued >= int(book["NumStorage"]):
                    raise BusinessError("The reservation queue for this book is full.")
                position = queued + 1
                tx_exec(conn,
                        "INSERT INTO user_book (StudentId, BookId, BorrowTime, ReturnTime, BorrowState, "
                        "BookingState) VALUES (?, ?, ?, NULL, 0, ?)", (sid, bid, _today_str(), position))
                tx_exec(conn,
                        "UPDATE book SET NumBookinged = NumBookinged + 1, UpdateTime = CURRENT_TIMESTAMP "
                        "WHERE BookId = ?", (bid,))
            log_operation("BOOK_RESERVE", sid, f"reserved {bid} at queue position {position}")
            return True, (f"Reservation successful for '{book['BookName']}'. "
                          f"Your queue number is {position}.")
        except BusinessError as exc:
            return False, str(exc)
        except DatabaseError:
            return False, "Reservation failed because of a database error. Please try again later."

    def cancel_reservation(self, student_id, book_id):
        """Leave the reservation queue. Returns (success, message)."""
        try:
            sid, bid = self._normalize(student_id, book_id)
            with db_manager.transaction() as conn:
                self._load_user(conn, sid)
                self._load_book(conn, bid)
                existing = self._active_reservation(conn, sid, bid)
                if existing is None:
                    raise BusinessError("You have no reservation for this book.")
                tx_exec(conn, "DELETE FROM user_book WHERE RecordId = ?", (existing["RecordId"],))
                self._shift_queue(conn, bid, existing["BookingState"])
            log_operation("BOOK_RESERVE_CANCEL", sid, f"cancelled reservation for {bid}")
            return True, "Your reservation has been cancelled."
        except BusinessError as exc:
            return False, str(exc)
        except DatabaseError:
            return False, "Cancellation failed because of a database error."

    # ----- queries ---------------------------------------------------------
    def get_user_circulation(self, student_id):
        """Return {'borrowed': [...], 'history': [...], 'reservations': [...]} for a user."""
        sid = (student_id or "").strip()
        result = {"borrowed": [], "history": [], "reservations": []}
        try:
            borrowed = db_manager.execute_query(
                "SELECT u.BookId, b.BookName, u.BorrowTime FROM user_book u "
                "JOIN book b ON b.BookId = u.BookId WHERE u.StudentId = ? AND u.BorrowState = 1 "
                "ORDER BY u.BorrowTime", (sid,))
            for row in borrowed:
                row["DueDate"], row["Status"] = loan_due_info(row["BorrowTime"])
            result["borrowed"] = borrowed
            result["history"] = db_manager.execute_query(
                "SELECT u.BookId, b.BookName, u.BorrowTime, u.ReturnTime FROM user_book u "
                "JOIN book b ON b.BookId = u.BookId WHERE u.StudentId = ? AND u.BorrowState = 0 "
                "AND u.ReturnTime IS NOT NULL ORDER BY u.ReturnTime DESC", (sid,))
            result["reservations"] = db_manager.execute_query(
                "SELECT u.BookId, b.BookName, u.BookingState AS QueueNumber, u.BorrowTime AS RequestTime "
                "FROM user_book u JOIN book b ON b.BookId = u.BookId "
                "WHERE u.StudentId = ? AND u.BorrowState = 0 AND u.BookingState > 0 "
                "ORDER BY u.BookingState", (sid,))
        except DatabaseError as exc:
            log_error("CIRCULATION_QUERY", str(exc))
        return result

    def list_active_loans(self):
        """All current loans with due date and overdue status (admin view)."""
        try:
            rows = db_manager.execute_query(
                "SELECT u.StudentId, u.BookId, b.BookName, u.BorrowTime FROM user_book u "
                "JOIN book b ON b.BookId = u.BookId WHERE u.BorrowState = 1 "
                "ORDER BY u.BorrowTime, u.StudentId")
        except DatabaseError:
            return []
        for row in rows:
            row["DueDate"], row["Status"] = loan_due_info(row["BorrowTime"])
        return rows

    def list_reservation_queues(self):
        """All reservation queues ordered by book and queue position (admin view)."""
        try:
            return db_manager.execute_query(
                "SELECT u.BookId, b.BookName, u.BookingState AS QueueNumber, u.StudentId, "
                "u.BorrowTime AS RequestTime FROM user_book u JOIN book b ON b.BookId = u.BookId "
                "WHERE u.BorrowState = 0 AND u.BookingState > 0 ORDER BY u.BookId, u.BookingState")
        except DatabaseError:
            return []


borrow_service = BorrowService()
