"""Circulation service: borrowing, returning, reserving and circulation queries."""
from config.settings import BORROW_LIMIT_ADMIN, BORROW_LIMIT_USER, RESERVATION_CAP
from services.auth_service import auth_service
from services.book_service import book_service, recalculate_reserved_count
from services.user_service import user_service
from utils.database import DB_ERRORS, db_manager, fetch_one
from utils.date_utils import due_date_str, is_overdue, today_str
from utils.logger import log_error, log_operation
from utils.validators import clean_text, validator


class BorrowService:
    """Implements borrow, return and reservation business rules."""

    def _limit_for(self, user):
        return BORROW_LIMIT_ADMIN if int(user.get("IsAdmin") or 0) == 1 else BORROW_LIMIT_USER

    def _verify_identity(self, student_id):
        """Verify a session is logged in, the student exists, and the session may act on that account.
        Returns (user, error)."""
        current = auth_service.current_user
        if current is None:
            return None, ("Identity verification required: please log in before borrowing, "
                          "returning or reserving books.")
        sid = clean_text(student_id)
        ok, message = validator.validate_student_id(sid)
        if not ok:
            return None, message
        user = user_service.get_user_by_id(sid)
        if user is None:
            return None, "Identity verification failed: this student ID is not registered."
        if current["StudentId"] != user["StudentId"] and not auth_service.is_admin():
            return None, "Identity verification failed: you can only operate on your own account."
        return user, ""

    def borrow_book(self, student_id, book_id):
        """Borrow a book. Checks identity, stock, duplicates and the borrowing limit. Returns (success, message)."""
        user, error = self._verify_identity(student_id)
        if error:
            return False, error
        sid = user["StudentId"]
        bid = clean_text(book_id)
        ok, message = validator.validate_book_id(bid)
        if not ok:
            return False, message
        limit = self._limit_for(user)
        today = today_str()
        try:
            with db_manager.transaction() as conn:
                book = fetch_one(conn, "SELECT BookName, NumCanBorrow FROM book WHERE BookId = ?", (bid,))
                if book is None:
                    return False, "Book not found. Please check the book ID."
                title = book["BookName"]
                record = fetch_one(conn, "SELECT * FROM user_book WHERE StudentId = ? AND BookId = ?", (sid, bid))
                if record is not None and int(record["BorrowState"]) == 1:
                    return False, f"Duplicate borrowing: you already have '{title}' on loan."
                active = fetch_one(
                    conn, "SELECT COUNT(*) AS cnt FROM user_book WHERE StudentId = ? AND BorrowState = 1", (sid,)
                )["cnt"]
                if active >= limit:
                    return False, (f"Borrowing limit reached: at most {limit} books for your account type. "
                                   "Please return a book first.")
                if int(book["NumCanBorrow"]) <= 0:
                    return False, (f"Insufficient stock: no copies of '{title}' are available. "
                                   "You can reserve it to join the queue.")
                old_position = int(record["BookingState"]) if record is not None else 0
                conn.execute(
                    "UPDATE book SET NumStorage = NumStorage - 1, NumCanBorrow = NumCanBorrow - 1, "
                    "UpdateTime = CURRENT_TIMESTAMP WHERE BookId = ?",
                    (bid,),
                )
                if record is not None:
                    conn.execute(
                        "UPDATE user_book SET BorrowState = 1, BookingState = 0, BorrowTime = ?, "
                        "ReturnTime = NULL, UpdateTime = CURRENT_TIMESTAMP WHERE StudentId = ? AND BookId = ?",
                        (today, sid, bid),
                    )
                    if old_position > 0:
                        conn.execute(
                            "UPDATE user_book SET BookingState = BookingState - 1 "
                            "WHERE BookId = ? AND BookingState > ?",
                            (bid, old_position),
                        )
                else:
                    conn.execute(
                        "INSERT INTO user_book (StudentId, BookId, BorrowTime, ReturnTime, BorrowState, BookingState) "
                        "VALUES (?, ?, ?, NULL, 1, 0)",
                        (sid, bid, today),
                    )
                recalculate_reserved_count(conn, bid)
                stock_left = int(book["NumCanBorrow"]) - 1
        except DB_ERRORS as exc:
            log_error("borrow_book", str(exc))
            return False, "Borrowing failed because of a database error. Please try again."
        log_operation("borrow", sid, f"Borrowed book {bid}")
        return True, (f"Borrowing successful! '{title}' (ID: {bid}) borrowed on {today}. "
                      f"Due date: {due_date_str(today)}. Copies left: {stock_left}.")

    def return_book(self, student_id, book_id):
        """Return a borrowed book, restoring stock and notifying the next reservation. Returns (success, message)."""
        user, error = self._verify_identity(student_id)
        if error:
            return False, error
        sid = user["StudentId"]
        bid = clean_text(book_id)
        ok, message = validator.validate_book_id(bid)
        if not ok:
            return False, message
        today = today_str()
        try:
            with db_manager.transaction() as conn:
                record = fetch_one(conn, "SELECT * FROM user_book WHERE StudentId = ? AND BookId = ?", (sid, bid))
                if record is None or int(record["BorrowState"]) != 1:
                    return False, "No active loan found for this book on your account."
                book = fetch_one(conn, "SELECT BookName FROM book WHERE BookId = ?", (bid,))
                title = book["BookName"] if book else bid
                conn.execute(
                    "UPDATE user_book SET BorrowState = 0, BookingState = 0, ReturnTime = ?, "
                    "UpdateTime = CURRENT_TIMESTAMP WHERE StudentId = ? AND BookId = ?",
                    (today, sid, bid),
                )
                conn.execute(
                    "UPDATE book SET NumStorage = NumStorage + 1, NumCanBorrow = NumCanBorrow + 1, "
                    "UpdateTime = CURRENT_TIMESTAMP WHERE BookId = ?",
                    (bid,),
                )
                recalculate_reserved_count(conn, bid)
                next_row = fetch_one(
                    conn,
                    "SELECT StudentId FROM user_book WHERE BookId = ? AND BookingState > 0 "
                    "ORDER BY BookingState LIMIT 1",
                    (bid,),
                )
        except DB_ERRORS as exc:
            log_error("return_book", str(exc))
            return False, "Return failed because of a database error. Please try again."
        message_text = f"Return successful! '{title}' (ID: {bid}) returned on {today}. Stock restored by 1."
        if next_row is not None:
            message_text += (f" Reservation queue: the next reader (student ID {next_row['StudentId']}) "
                             "has been notified that the book is available.")
            log_operation("notify", next_row["StudentId"], f"Book {bid} available for reservation holder")
        log_operation("return", sid, f"Returned book {bid}")
        return True, message_text

    def reserve_book(self, student_id, book_id):
        """Join the reservation queue for an out-of-stock book. Returns (success, message with queue number)."""
        user, error = self._verify_identity(student_id)
        if error:
            return False, error
        sid = user["StudentId"]
        bid = clean_text(book_id)
        ok, message = validator.validate_book_id(bid)
        if not ok:
            return False, message
        today = today_str()
        try:
            with db_manager.transaction() as conn:
                book = fetch_one(conn, "SELECT BookName, NumCanBorrow, NumBookinged FROM book WHERE BookId = ?", (bid,))
                if book is None:
                    return False, "Book not found. Please check the book ID."
                title = book["BookName"]
                record = fetch_one(conn, "SELECT * FROM user_book WHERE StudentId = ? AND BookId = ?", (sid, bid))
                if record is not None and int(record["BorrowState"]) == 1:
                    return False, f"You currently have '{title}' on loan; a reservation is not needed."
                if record is not None and int(record["BookingState"]) > 0:
                    return False, (f"You are already in the reservation queue for '{title}' "
                                   f"at position {record['BookingState']}.")
                if int(book["NumCanBorrow"]) > 0:
                    return False, f"'{title}' is currently available. Please borrow it instead of reserving."
                if int(book["NumBookinged"]) >= RESERVATION_CAP:
                    return False, f"The reservation queue for '{title}' is full (maximum {RESERVATION_CAP})."
                position = int(fetch_one(
                    conn,
                    "SELECT COALESCE(MAX(BookingState), 0) AS pos FROM user_book WHERE BookId = ? AND BookingState > 0",
                    (bid,),
                )["pos"]) + 1
                if record is not None:
                    conn.execute(
                        "UPDATE user_book SET BorrowState = 0, BookingState = ?, BorrowTime = ?, ReturnTime = NULL, "
                        "UpdateTime = CURRENT_TIMESTAMP WHERE StudentId = ? AND BookId = ?",
                        (position, today, sid, bid),
                    )
                else:
                    conn.execute(
                        "INSERT INTO user_book (StudentId, BookId, BorrowTime, ReturnTime, BorrowState, BookingState) "
                        "VALUES (?, ?, ?, NULL, 0, ?)",
                        (sid, bid, today, position),
                    )
                recalculate_reserved_count(conn, bid)
        except DB_ERRORS as exc:
            log_error("reserve_book", str(exc))
            return False, "Reservation failed because of a database error. Please try again."
        log_operation("reserve", sid, f"Reserved book {bid} at queue position {position}")
        return True, f"Reservation successful for '{title}'. Your queue number is {position}."

    def _loan_rows(self, where_clause, params=()):
        sql = (
            "SELECT ub.StudentId, u.Name, ub.BookId, b.BookName, ub.BorrowTime, ub.ReturnTime, "
            "ub.BorrowState, ub.BookingState "
            "FROM user_book ub "
            "JOIN book b ON b.BookId = ub.BookId "
            "JOIN user u ON u.StudentId = ub.StudentId "
            f"WHERE {where_clause} ORDER BY ub.BorrowTime DESC, ub.BookId"
        )
        rows = db_manager.execute_query(sql, params)
        for row in rows:
            if int(row["BorrowState"]) == 1:
                row["DueDate"] = due_date_str(row["BorrowTime"])
                row["Overdue"] = "YES" if is_overdue(row["BorrowTime"]) else "no"
            else:
                row["DueDate"] = ""
                row["Overdue"] = ""
        return rows

    def get_user_history(self, student_id):
        """Return a user's borrowed, reserved and returned records in separate lists."""
        result = {"borrowed": [], "reserved": [], "returned": []}
        sid = clean_text(student_id)
        if not sid:
            return result
        for row in self._loan_rows("ub.StudentId = ?", (sid,)):
            if int(row["BorrowState"]) == 1:
                result["borrowed"].append(row)
            elif int(row["BookingState"]) > 0:
                result["reserved"].append(row)
            elif row["ReturnTime"]:
                result["returned"].append(row)
        return result

    def get_active_loans(self):
        """All currently borrowed books, with due dates and overdue flags."""
        return self._loan_rows("ub.BorrowState = 1")

    def get_overdue_loans(self):
        return [row for row in self.get_active_loans() if row["Overdue"] == "YES"]

    def get_reservation_queue(self):
        """All reservations ordered by book and queue position."""
        rows = self._loan_rows("ub.BookingState > 0")
        return sorted(rows, key=lambda r: (r["BookId"], int(r["BookingState"])))


borrow_service = BorrowService()
