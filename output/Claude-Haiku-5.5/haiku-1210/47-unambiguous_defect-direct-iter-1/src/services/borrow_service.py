"""Circulation service: borrowing, returning, reserving and cancelling reservations."""
from config.settings import BORROW_LIMITS
from utils.dates import due_date_str, today_str
from utils.database import DatabaseError, db_manager, query_rows, scalar
from utils.logger import log_operation


def _clean(value):
    return "" if value is None else str(value).strip()


def _get_record(conn, student_id, book_id):
    rows = query_rows(conn, "SELECT * FROM user_book WHERE StudentId = ? AND BookId = ?",
                      (student_id, book_id))
    return rows[0] if rows else None


def _compact_queue(conn, book_id):
    """Renumber reservation positions of a book as 1..n, keeping queue order."""
    rows = query_rows(conn,
                      "SELECT StudentId FROM user_book WHERE BookId = ? AND BookingState > 0 "
                      "ORDER BY BookingState", (book_id,))
    for position, row in enumerate(rows, start=1):
        conn.execute("UPDATE user_book SET BookingState = ? WHERE StudentId = ? AND BookId = ?",
                     (position, row["StudentId"], book_id))


class BorrowService:
    @staticmethod
    def _validate_ids(student_id, book_id):
        if not student_id:
            return False, "Identity verification failed: please log in first."
        if not book_id:
            return False, "Book ID cannot be empty."
        return True, ""

    def borrow_book(self, student_id, book_id):
        """Borrow a book. Returns (bool success, str message)."""
        sid, bid = _clean(student_id), _clean(book_id)
        ok, message = self._validate_ids(sid, bid)
        if not ok:
            return False, message
        try:
            with db_manager.transaction() as conn:
                users = query_rows(conn, "SELECT StudentId, IsAdmin FROM user WHERE StudentId = ?", (sid,))
                if not users:
                    return False, "Identity verification failed: student ID is not registered."
                books = query_rows(conn, "SELECT * FROM book WHERE BookId = ?", (bid,))
                if not books:
                    return False, f"Book '{bid}' does not exist."
                book = books[0]
                title = book["BookName"]

                record = _get_record(conn, sid, bid)
                if record and record["BorrowState"] == 1:
                    return False, (f"Duplicate borrow: you already have '{title}' on loan "
                                   f"(due {due_date_str(record['BorrowTime'])}).")

                role = "admin" if users[0]["IsAdmin"] == 1 else "user"
                limit = BORROW_LIMITS[role]
                active = scalar(conn, "SELECT COUNT(*) FROM user_book WHERE StudentId = ? AND BorrowState = 1",
                                (sid,))
                if active >= limit:
                    return False, (f"Borrowing limit reached: {role} accounts may hold at most {limit} "
                                   f"books at a time (currently {active}).")

                position = record["BookingState"] if record else 0
                available = book["NumCanBorrow"]
                queued = book["NumBookinged"]
                if position > 0:
                    if available < position:
                        return False, (f"Insufficient stock: you are #{position} in the reservation queue, "
                                       f"but only {available} copy(ies) are available.")
                else:
                    if available <= 0:
                        return False, f"Insufficient stock: '{title}' has no copies available. You may reserve it."
                    if available <= queued:
                        return False, (f"Insufficient stock: the remaining copies are reserved for {queued} "
                                       f"user(s) in the queue. Please reserve the book instead.")

                today = today_str()
                if record:
                    conn.execute(
                        "UPDATE user_book SET BorrowState = 1, BorrowTime = ?, ReturnTime = NULL, "
                        "BookingState = 0, UpdateTime = CURRENT_TIMESTAMP WHERE StudentId = ? AND BookId = ?",
                        (today, sid, bid))
                    if position > 0:
                        conn.execute("UPDATE book SET NumBookinged = NumBookinged - 1 WHERE BookId = ?", (bid,))
                        _compact_queue(conn, bid)
                else:
                    conn.execute(
                        "INSERT INTO user_book (StudentId, BookId, BorrowTime, ReturnTime, BorrowState, BookingState) "
                        "VALUES (?, ?, ?, NULL, 1, 0)",
                        (sid, bid, today))
                conn.execute("INSERT INTO borrow_history (StudentId, BookId, BorrowTime) VALUES (?, ?, ?)",
                             (sid, bid, today))
                conn.execute(
                    "UPDATE book SET NumCanBorrow = NumCanBorrow - 1, UpdateTime = CURRENT_TIMESTAMP WHERE BookId = ?",
                    (bid,))
                due = due_date_str(today)
                log_operation("BORROW", sid, f"book={bid} due={due}")
                return True, (f"Borrow successful! '{title}' is due on {due}. "
                              f"Copies now available: {available - 1}.")
        except DatabaseError:
            return False, "Borrow failed due to a database error; no changes were made."

    def return_book(self, student_id, book_id):
        """Return a borrowed book. Returns (bool success, str message)."""
        sid, bid = _clean(student_id), _clean(book_id)
        ok, message = self._validate_ids(sid, bid)
        if not ok:
            return False, message
        try:
            with db_manager.transaction() as conn:
                record = _get_record(conn, sid, bid)
                if record is None or record["BorrowState"] != 1:
                    return False, "No active loan of this book was found under your student ID."
                today = today_str()
                conn.execute(
                    "UPDATE user_book SET BorrowState = 0, ReturnTime = ?, UpdateTime = CURRENT_TIMESTAMP "
                    "WHERE StudentId = ? AND BookId = ?",
                    (today, sid, bid))
                conn.execute(
                    "UPDATE borrow_history SET ReturnTime = ? WHERE HistoryId = ("
                    "SELECT HistoryId FROM borrow_history WHERE StudentId = ? AND BookId = ? "
                    "AND ReturnTime IS NULL ORDER BY HistoryId DESC LIMIT 1)",
                    (today, sid, bid))
                conn.execute(
                    "UPDATE book SET NumCanBorrow = MIN(NumCanBorrow + 1, NumStorage), "
                    "UpdateTime = CURRENT_TIMESTAMP WHERE BookId = ?",
                    (bid,))
                book = query_rows(conn, "SELECT BookName, NumBookinged FROM book WHERE BookId = ?", (bid,))[0]
                message = f"Return successful! '{book['BookName']}' was returned on {today}."
                if book["NumBookinged"] > 0:
                    nxt = query_rows(conn, "SELECT StudentId FROM user_book WHERE BookId = ? AND BookingState = 1",
                                     (bid,))
                    if nxt:
                        next_sid = nxt[0]["StudentId"]
                        message += (f" Reservation queue: the next user ({next_sid}) has been notified "
                                    f"and can borrow the book now.")
                        log_operation("NOTIFY", next_sid, f"Book {bid} available for reservation holder")
                log_operation("RETURN", sid, f"book={bid}")
                return True, message
        except DatabaseError:
            return False, "Return failed due to a database error; no changes were made."

    def reserve_book(self, student_id, book_id):
        """Join the reservation queue for an out-of-stock book. Returns (bool, str)."""
        sid, bid = _clean(student_id), _clean(book_id)
        ok, message = self._validate_ids(sid, bid)
        if not ok:
            return False, message
        try:
            with db_manager.transaction() as conn:
                if not query_rows(conn, "SELECT StudentId FROM user WHERE StudentId = ?", (sid,)):
                    return False, "Identity verification failed: student ID is not registered."
                books = query_rows(conn, "SELECT * FROM book WHERE BookId = ?", (bid,))
                if not books:
                    return False, f"Book '{bid}' does not exist."
                book = books[0]
                record = _get_record(conn, sid, bid)
                if record and record["BorrowState"] == 1:
                    return False, "You already have this book on loan; no reservation is needed."
                if record and record["BookingState"] > 0:
                    return False, f"You are already in the reservation queue (position {record['BookingState']})."
                if book["NumCanBorrow"] > book["NumBookinged"]:
                    return False, "Copies are currently available. Please borrow the book directly."
                if book["NumBookinged"] >= book["NumStorage"]:
                    return False, "The reservation queue is full (reservations cannot exceed the stock quantity)."
                position = book["NumBookinged"] + 1
                today = today_str()
                if record:
                    conn.execute(
                        "UPDATE user_book SET BorrowTime = ?, ReturnTime = NULL, BorrowState = 0, "
                        "BookingState = ?, UpdateTime = CURRENT_TIMESTAMP WHERE StudentId = ? AND BookId = ?",
                        (today, position, sid, bid))
                else:
                    conn.execute(
                        "INSERT INTO user_book (StudentId, BookId, BorrowTime, ReturnTime, BorrowState, BookingState) "
                        "VALUES (?, ?, ?, NULL, 0, ?)",
                        (sid, bid, today, position))
                conn.execute(
                    "UPDATE book SET NumBookinged = NumBookinged + 1, UpdateTime = CURRENT_TIMESTAMP WHERE BookId = ?",
                    (bid,))
                log_operation("RESERVE", sid, f"book={bid} queue_number={position}")
                return True, (f"Reservation successful! Queue number: {position} for '{book['BookName']}'. "
                              f"You will be able to borrow it when your turn comes.")
        except DatabaseError:
            return False, "Reservation failed due to a database error; no changes were made."

    def cancel_reservation(self, student_id, book_id):
        """Cancel a reservation and renumber the queue. Returns (bool, str)."""
        sid, bid = _clean(student_id), _clean(book_id)
        ok, message = self._validate_ids(sid, bid)
        if not ok:
            return False, message
        try:
            with db_manager.transaction() as conn:
                record = _get_record(conn, sid, bid)
                if record is None or record["BookingState"] <= 0:
                    return False, "You have no reservation for this book."
                conn.execute("DELETE FROM user_book WHERE StudentId = ? AND BookId = ?", (sid, bid))
                conn.execute("UPDATE book SET NumBookinged = MAX(NumBookinged - 1, 0) WHERE BookId = ?", (bid,))
                _compact_queue(conn, bid)
                log_operation("CANCEL_RESERVATION", sid, f"book={bid}")
                return True, "Reservation cancelled. The queue has been updated."
        except DatabaseError:
            return False, "Cancellation failed due to a database error; no changes were made."


borrow_service = BorrowService()
