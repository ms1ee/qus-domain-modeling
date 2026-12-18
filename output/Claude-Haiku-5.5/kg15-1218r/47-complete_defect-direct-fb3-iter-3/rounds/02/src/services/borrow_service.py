"""Circulation services: borrowing, returning, reserving and circulation queries."""
from datetime import date, timedelta

from config.settings import LOAN_PERIOD_DAYS, MAX_BORROW_LIMIT
from services.auth_service import auth_service
from services.inventory import count_active_loans, sync_reservation_queue
from utils.database import DatabaseError, TransactionRejected, db_manager
from utils.logger import log_error, log_operation
from utils.validators import first_error, validator

DB_ERROR = "The operation could not be completed due to a database error. No changes were made."


def due_date_for(borrow_time):
    """Return the due date (date object) for a loan started on borrow_time (YYYY-MM-DD)."""
    return date.fromisoformat(str(borrow_time)) + timedelta(days=LOAN_PERIOD_DAYS)


def is_overdue(borrow_time, today=None):
    today = today or date.today()
    return today > due_date_for(borrow_time)


def _decorate_loans(rows):
    today = date.today()
    for row in rows:
        due = due_date_for(row["BorrowTime"])
        row["DueDate"] = due.isoformat()
        row["Overdue"] = today > due
    return rows


class BorrowService:
    """Borrowing, returning and reservation operations with business-rule checks."""

    @staticmethod
    def _active_loan_exists(conn, sid, bid):
        rows = db_manager.query_on(
            conn,
            "SELECT RecordId FROM user_book WHERE StudentId = ? AND BookId = ? AND BorrowState = 1",
            (sid, bid),
        )
        return bool(rows)

    @staticmethod
    def _reservation_rows(conn, sid, bid):
        return db_manager.query_on(
            conn,
            "SELECT RecordId, BookingState FROM user_book WHERE StudentId = ? AND BookId = ? "
            "AND BookingState > 0 AND BorrowState = 0 AND ReturnTime IS NULL ORDER BY BookingState LIMIT 1",
            (sid, bid),
        )

    def borrow_book(self, student_id, book_id):
        """Borrow a book. Returns (bool success, str message)."""
        current = auth_service.current_user
        if current is None:
            return False, "Authentication required: please log in before borrowing books."
        error = first_error(validator.validate_student_id(student_id), validator.validate_book_id(book_id))
        if error:
            return False, error
        sid = str(student_id).strip()
        if current["StudentId"] != sid:
            return False, "You can only borrow books for your own account."
        bid = str(book_id).strip()
        today = date.today().isoformat()
        try:
            with db_manager.transaction() as conn:
                if not db_manager.query_on(conn, "SELECT StudentId FROM user WHERE StudentId = ?", (sid,)):
                    raise TransactionRejected("User not found.")
                rows = db_manager.query_on(conn, "SELECT * FROM book WHERE BookId = ?", (bid,))
                if not rows:
                    raise TransactionRejected("Book not found. Please check the book ID.")
                book = rows[0]
                active = db_manager.query_on(
                    conn, "SELECT COUNT(*) AS cnt FROM user_book WHERE StudentId = ? AND BorrowState = 1", (sid,)
                )[0]["cnt"]
                if active >= MAX_BORROW_LIMIT:
                    raise TransactionRejected(
                        f"Borrowing limit reached: you may hold at most {MAX_BORROW_LIMIT} books. "
                        "Please return a book first."
                    )
                if self._active_loan_exists(conn, sid, bid):
                    raise TransactionRejected("You have already borrowed this book.")
                reservation = self._reservation_rows(conn, sid, bid)
                available = int(book["NumCanBorrow"] or 0)
                if int(book["NumStorage"] or 0) <= 0 or available <= 0:
                    raise TransactionRejected(
                        "Insufficient stock: no copies are available now. You can reserve this book to join the queue."
                    )
                if reservation:
                    position = int(reservation[0]["BookingState"])
                    if position > available:
                        raise TransactionRejected(
                            f"Copies are reserved for users ahead of you (your queue position: {position})."
                        )
                    db_manager.update_on(
                        conn,
                        "UPDATE user_book SET BorrowState = 1, BookingState = 0, BorrowTime = ?, "
                        "UpdateTime = CURRENT_TIMESTAMP WHERE RecordId = ?",
                        (today, reservation[0]["RecordId"]),
                    )
                else:
                    if available <= int(book["NumBookinged"] or 0):
                        raise TransactionRejected(
                            "All available copies are reserved by other users. Please reserve this book instead."
                        )
                    db_manager.update_on(
                        conn,
                        "INSERT INTO user_book (StudentId, BookId, BorrowTime, ReturnTime, BorrowState, BookingState) "
                        "VALUES (?, ?, ?, NULL, 1, 0)",
                        (sid, bid, today),
                    )
                db_manager.update_on(
                    conn,
                    "UPDATE book SET NumStorage = NumStorage - 1, NumCanBorrow = NumCanBorrow - 1, "
                    "UpdateTime = CURRENT_TIMESTAMP WHERE BookId = ?",
                    (bid,),
                )
                sync_reservation_queue(conn, bid)
                title = book["BookName"]
        except TransactionRejected as exc:
            return False, str(exc)
        except DatabaseError as exc:
            log_error("borrow", str(exc))
            return False, DB_ERROR
        due = due_date_for(today).isoformat()
        log_operation("BORROW", sid, f"Borrowed {bid} '{title}', due {due}")
        return True, (f"Borrow successful! '{title}' (ID: {bid}) has been borrowed on {today}. "
                      f"Due date: {due} ({LOAN_PERIOD_DAYS}-day loan period).")

    def return_book(self, student_id, book_id):
        """Return a borrowed book. Returns (bool success, str message)."""
        error = first_error(validator.validate_student_id(student_id), validator.validate_book_id(book_id))
        if error:
            return False, error
        sid = str(student_id).strip()
        bid = str(book_id).strip()
        today = date.today().isoformat()
        try:
            with db_manager.transaction() as conn:
                loans = db_manager.query_on(
                    conn,
                    "SELECT RecordId FROM user_book WHERE StudentId = ? AND BookId = ? AND BorrowState = 1 "
                    "ORDER BY BorrowTime, RecordId LIMIT 1",
                    (sid, bid),
                )
                if not loans:
                    raise TransactionRejected("No active loan of this book was found for this student ID.")
                db_manager.update_on(
                    conn,
                    "UPDATE user_book SET BorrowState = 0, ReturnTime = ?, UpdateTime = CURRENT_TIMESTAMP "
                    "WHERE RecordId = ?",
                    (today, loans[0]["RecordId"]),
                )
                db_manager.update_on(
                    conn,
                    "UPDATE book SET NumStorage = NumStorage + 1, NumCanBorrow = NumCanBorrow + 1, "
                    "UpdateTime = CURRENT_TIMESTAMP WHERE BookId = ?",
                    (bid,),
                )
                title = db_manager.query_on(conn, "SELECT BookName FROM book WHERE BookId = ?", (bid,))[0]["BookName"]
                head = db_manager.query_on(
                    conn,
                    "SELECT StudentId FROM user_book WHERE BookId = ? AND BookingState = 1 "
                    "AND BorrowState = 0 AND ReturnTime IS NULL",
                    (bid,),
                )
                sync_reservation_queue(conn, bid)
        except TransactionRejected as exc:
            return False, str(exc)
        except DatabaseError as exc:
            log_error("return", str(exc))
            return False, DB_ERROR
        message = f"Return successful! '{title}' (ID: {bid}) was returned on {today}."
        if head:
            next_user = head[0]["StudentId"]
            message += f" Stock is now available for the next reserved user ({next_user})."
            log_operation("RESERVATION_NOTIFY", next_user, f"Book {bid} is available")
        log_operation("RETURN", sid, f"Returned {bid} '{title}'")
        return True, message

    def reserve_book(self, student_id, book_id):
        """Join the reservation queue for an out-of-stock book. Returns (bool, message with queue number)."""
        error = first_error(validator.validate_student_id(student_id), validator.validate_book_id(book_id))
        if error:
            return False, error
        sid = str(student_id).strip()
        bid = str(book_id).strip()
        today = date.today().isoformat()
        try:
            with db_manager.transaction() as conn:
                if not db_manager.query_on(conn, "SELECT StudentId FROM user WHERE StudentId = ?", (sid,)):
                    raise TransactionRejected("User not found.")
                rows = db_manager.query_on(conn, "SELECT * FROM book WHERE BookId = ?", (bid,))
                if not rows:
                    raise TransactionRejected("Book not found. Please check the book ID.")
                book = rows[0]
                if int(book["NumCanBorrow"] or 0) > 0:
                    raise TransactionRejected(
                        "Copies are available now. Please borrow the book instead of reserving it."
                    )
                if self._active_loan_exists(conn, sid, bid):
                    raise TransactionRejected("You are currently borrowing this book.")
                existing = self._reservation_rows(conn, sid, bid)
                if existing:
                    raise TransactionRejected(
                        f"You have already reserved this book (queue number: {existing[0]['BookingState']})."
                    )
                capacity = int(book["NumStorage"] or 0) + count_active_loans(conn, bid)
                pending = int(book["NumBookinged"] or 0)
                if pending >= capacity:
                    raise TransactionRejected(
                        "The reservation queue is full for this book (reservations cannot exceed the number of copies)."
                    )
                db_manager.update_on(
                    conn,
                    "INSERT INTO user_book (StudentId, BookId, BorrowTime, ReturnTime, BorrowState, BookingState) "
                    "VALUES (?, ?, ?, NULL, 0, ?)",
                    (sid, bid, today, pending + 1),
                )
                position = sync_reservation_queue(conn, bid)
                title = book["BookName"]
        except TransactionRejected as exc:
            return False, str(exc)
        except DatabaseError as exc:
            log_error("reserve", str(exc))
            return False, DB_ERROR
        log_operation("RESERVE", sid, f"Reserved {bid} '{title}', queue number {position}")
        return True, (f"Reservation successful! '{title}' (ID: {bid}). "
                      f"Your queue number is {position}.")

    def cancel_reservation(self, student_id, book_id):
        """Cancel a pending reservation. Returns (bool, message)."""
        sid = str(student_id).strip()
        bid = str(book_id).strip()
        try:
            with db_manager.transaction() as conn:
                rows = self._reservation_rows(conn, sid, bid)
                if not rows:
                    raise TransactionRejected("No pending reservation for this book was found.")
                db_manager.update_on(conn, "DELETE FROM user_book WHERE RecordId = ?", (rows[0]["RecordId"],))
                sync_reservation_queue(conn, bid)
        except TransactionRejected as exc:
            return False, str(exc)
        except DatabaseError:
            return False, DB_ERROR
        log_operation("RESERVE_CANCEL", sid, f"Cancelled reservation for {bid}")
        return True, f"Reservation for book {bid} has been cancelled."

    def get_user_history(self, student_id):
        """Return {'current', 'reservations', 'past'} lists for a user, or None on database error."""
        sid = str(student_id).strip()
        try:
            current = _decorate_loans(db_manager.execute_query(
                "SELECT ub.RecordId, ub.BookId, b.BookName, ub.BorrowTime FROM user_book ub "
                "JOIN book b ON b.BookId = ub.BookId WHERE ub.StudentId = ? AND ub.BorrowState = 1 "
                "ORDER BY ub.BorrowTime",
                (sid,),
            ))
            reservations = db_manager.execute_query(
                "SELECT ub.BookingState, ub.BookId, b.BookName, ub.BorrowTime FROM user_book ub "
                "JOIN book b ON b.BookId = ub.BookId WHERE ub.StudentId = ? AND ub.BookingState > 0 "
                "AND ub.BorrowState = 0 AND ub.ReturnTime IS NULL ORDER BY ub.BookingState",
                (sid,),
            )
            past = db_manager.execute_query(
                "SELECT ub.BookId, b.BookName, ub.BorrowTime, ub.ReturnTime FROM user_book ub "
                "JOIN book b ON b.BookId = ub.BookId WHERE ub.StudentId = ? AND ub.BorrowState = 0 "
                "AND ub.ReturnTime IS NOT NULL ORDER BY ub.ReturnTime DESC, ub.RecordId DESC",
                (sid,),
            )
        except DatabaseError:
            return None
        return {"current": current, "reservations": reservations, "past": past}

    def get_active_loans(self):
        """All active loans with borrower and book info (for administrators), or None on error."""
        try:
            rows = db_manager.execute_query(
                "SELECT ub.StudentId, u.Name, ub.BookId, b.BookName, ub.BorrowTime FROM user_book ub "
                "JOIN user u ON u.StudentId = ub.StudentId JOIN book b ON b.BookId = ub.BookId "
                "WHERE ub.BorrowState = 1 ORDER BY ub.BorrowTime, ub.RecordId"
            )
        except DatabaseError:
            return None
        return _decorate_loans(rows)

    def get_all_reservations(self):
        """All pending reservations in queue order, or None on error."""
        try:
            return db_manager.execute_query(
                "SELECT ub.BookId, b.BookName, ub.BookingState AS QueueNumber, ub.StudentId, u.Name "
                "FROM user_book ub JOIN user u ON u.StudentId = ub.StudentId "
                "JOIN book b ON b.BookId = ub.BookId WHERE ub.BookingState > 0 AND ub.BorrowState = 0 "
                "AND ub.ReturnTime IS NULL ORDER BY ub.BookId, ub.BookingState"
            )
        except DatabaseError:
            return None

    def get_book_status(self, book_id):
        """Return {'book', 'loans', 'reservations'} for a book, or None if not found or on error."""
        bid = str(book_id).strip()
        try:
            rows = db_manager.execute_query("SELECT * FROM book WHERE BookId = ?", (bid,))
            if not rows:
                return None
            loans = _decorate_loans(db_manager.execute_query(
                "SELECT ub.StudentId, u.Name, ub.BorrowTime FROM user_book ub "
                "JOIN user u ON u.StudentId = ub.StudentId WHERE ub.BookId = ? AND ub.BorrowState = 1 "
                "ORDER BY ub.BorrowTime",
                (bid,),
            ))
            reservations = db_manager.execute_query(
                "SELECT ub.BookingState, ub.StudentId, u.Name FROM user_book ub "
                "JOIN user u ON u.StudentId = ub.StudentId WHERE ub.BookId = ? AND ub.BookingState > 0 "
                "AND ub.BorrowState = 0 AND ub.ReturnTime IS NULL ORDER BY ub.BookingState",
                (bid,),
            )
        except DatabaseError:
            return None
        return {"book": rows[0], "loans": loans, "reservations": reservations}

    def get_pending_notifications(self, student_id):
        """Messages for reserved books that are now available to this user."""
        try:
            rows = db_manager.execute_query(
                "SELECT b.BookName, b.BookId FROM user_book ub JOIN book b ON b.BookId = ub.BookId "
                "WHERE ub.StudentId = ? AND ub.BookingState = 1 AND ub.BorrowState = 0 "
                "AND ub.ReturnTime IS NULL AND b.NumCanBorrow > 0",
                (str(student_id).strip(),),
            )
        except DatabaseError:
            return []
        return [f"'{r['BookName']}' (ID: {r['BookId']}) is now available for you. Please borrow it soon."
                for r in rows]


borrow_service = BorrowService()
