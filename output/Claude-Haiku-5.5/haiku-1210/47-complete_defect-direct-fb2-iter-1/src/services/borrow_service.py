"""Circulation: borrowing, returning, reserving and personal circulation records."""
from config.settings import APP_SETTINGS
from services.auth_service import auth_service
from services.reservation_queue import remove_reservation_row
from utils.database import DatabaseError, db_manager
from utils.date_utils import compute_due_date, is_overdue, today_str
from utils.logger import log_operation, log_system_event
from utils.validators import clean_text


def _decorate_loan(row):
    row["DueDate"] = compute_due_date(row["BorrowTime"])
    row["Overdue"] = is_overdue(row["BorrowTime"], row.get("ReturnTime"))
    return row


class BorrowService:
    """Circulation business rules. Permission checks happen in the menus."""

    def borrow_book(self, student_id, book_id):
        """Borrow one copy. Enforces login, duplicate, stock and borrowing-limit rules.

        Returns (success, message).
        """
        if not auth_service.is_logged_in():
            return False, "Please log in before borrowing books."
        sid = clean_text(student_id)
        bid = clean_text(book_id)
        if not sid:
            return False, "Student ID is required."
        if not bid:
            return False, "Book ID is required."
        if not auth_service.is_admin() and sid != auth_service.current_student_id():
            return False, "You can only borrow books for your own account."
        limit = APP_SETTINGS["max_borrow_limit"]
        try:
            with db_manager.transaction() as conn:
                if conn.execute("SELECT 1 FROM user WHERE StudentId = ?", (sid,)).fetchone() is None:
                    return False, "Student ID does not exist."
                book = conn.execute(
                    "SELECT BookName, NumStorage, NumCanBorrow FROM book WHERE BookId = ?", (bid,)
                ).fetchone()
                if book is None:
                    return False, "Book does not exist."
                title, stock, available = book
                if conn.execute(
                    "SELECT 1 FROM user_book WHERE StudentId = ? AND BookId = ? AND BorrowState = 1", (sid, bid)
                ).fetchone():
                    return False, "You have already borrowed this book and have not returned it."
                active = conn.execute(
                    "SELECT COUNT(*) FROM user_book WHERE StudentId = ? AND BorrowState = 1", (sid,)
                ).fetchone()[0]
                if active >= limit:
                    return False, (
                        f"Borrowing limit reached: you have reached the maximum of {limit} books "
                        f"(limit exceeded). Return a book before borrowing again."
                    )
                if min(stock, available) <= 0:
                    return False, f"Insufficient stock: '{title}' is out of stock. You can reserve it instead."
                today = today_str()
                conn.execute(
                    "INSERT INTO user_book (StudentId, BookId, BorrowTime, ReturnTime, BorrowState, BookingState) "
                    "VALUES (?, ?, ?, NULL, 1, 0)",
                    (sid, bid, today),
                )
                conn.execute(
                    "UPDATE book SET NumStorage = NumStorage - 1, NumCanBorrow = NumCanBorrow - 1, "
                    "UpdateTime = CURRENT_TIMESTAMP WHERE BookId = ?",
                    (bid,),
                )
                remaining = stock - 1
        except DatabaseError:
            return False, "Borrowing failed because of a database error. Please try again."
        log_operation("borrow", sid, f"book={bid}")
        return True, (f"Borrowed '{title}' successfully. Borrow date: {today}, "
                      f"due date: {compute_due_date(today)}. Remaining stock: {remaining}.")

    def return_book(self, student_id, book_id):
        """Return one borrowed copy and process the reservation queue. Returns (success, message)."""
        sid = clean_text(student_id)
        bid = clean_text(book_id)
        if not sid or not bid:
            return False, "Student ID and Book ID are required."
        notified = None
        try:
            with db_manager.transaction() as conn:
                loan = conn.execute(
                    "SELECT RecordId FROM user_book WHERE StudentId = ? AND BookId = ? AND BorrowState = 1 "
                    "ORDER BY BorrowTime, RecordId LIMIT 1",
                    (sid, bid),
                ).fetchone()
                if loan is None:
                    return False, "No active loan of this book was found for the student."
                today = today_str()
                conn.execute(
                    "UPDATE user_book SET BorrowState = 0, ReturnTime = ?, UpdateTime = CURRENT_TIMESTAMP "
                    "WHERE RecordId = ?",
                    (today, loan[0]),
                )
                conn.execute(
                    "UPDATE book SET NumStorage = NumStorage + 1, NumCanBorrow = NumCanBorrow + 1, "
                    "UpdateTime = CURRENT_TIMESTAMP WHERE BookId = ?",
                    (bid,),
                )
                title_row = conn.execute("SELECT BookName FROM book WHERE BookId = ?", (bid,)).fetchone()
                head = conn.execute(
                    "SELECT RecordId, StudentId FROM user_book WHERE BookId = ? AND BorrowState = 0 "
                    "AND BookingState > 0 ORDER BY BookingState LIMIT 1",
                    (bid,),
                ).fetchone()
                if head is not None:
                    remove_reservation_row(conn, head[0])
                    notified = head[1]
        except DatabaseError:
            return False, "Return failed because of a database error. Please try again."
        title = title_row[0] if title_row else bid
        log_operation("return", sid, f"book={bid}")
        message = f"Returned '{title}' successfully on {today}. Stock increased by 1."
        if notified:
            log_system_event("reservation_notice", f"book={bid} notified_user={notified}")
            message += f" Next in the reservation queue (student {notified}) has been notified that the book is available."
        return True, message

    def reserve_book(self, student_id, book_id):
        """Join the reservation queue for an out-of-stock book. Returns (success, message).

        The queue can hold at most as many reservations as copies currently on loan.
        """
        sid = clean_text(student_id)
        bid = clean_text(book_id)
        if not sid or not bid:
            return False, "Student ID and Book ID are required."
        try:
            with db_manager.transaction() as conn:
                if conn.execute("SELECT 1 FROM user WHERE StudentId = ?", (sid,)).fetchone() is None:
                    return False, "Student ID does not exist."
                book = conn.execute(
                    "SELECT BookName, NumStorage, NumCanBorrow FROM book WHERE BookId = ?", (bid,)
                ).fetchone()
                if book is None:
                    return False, "Book does not exist."
                title, stock, available = book
                if min(stock, available) > 0:
                    return False, "This book is currently available. Please borrow it instead of reserving."
                if conn.execute(
                    "SELECT 1 FROM user_book WHERE StudentId = ? AND BookId = ? AND BorrowState = 1", (sid, bid)
                ).fetchone():
                    return False, "You are currently borrowing this book."
                existing = conn.execute(
                    "SELECT BookingState FROM user_book WHERE StudentId = ? AND BookId = ? "
                    "AND BorrowState = 0 AND BookingState > 0",
                    (sid, bid),
                ).fetchone()
                if existing is not None:
                    return False, f"You are already in the reservation queue at position {existing[0]}."
                copies_out = conn.execute(
                    "SELECT COUNT(*) FROM user_book WHERE BookId = ? AND BorrowState = 1", (bid,)
                ).fetchone()[0]
                if copies_out == 0:
                    return False, "No copies are on loan, so there is no reservation queue for this book."
                queued = conn.execute(
                    "SELECT COUNT(*) FROM user_book WHERE BookId = ? AND BorrowState = 0 AND BookingState > 0",
                    (bid,),
                ).fetchone()[0]
                if queued >= copies_out:
                    return False, "The reservation queue for this book is full."
                position = conn.execute(
                    "SELECT COALESCE(MAX(BookingState), 0) + 1 FROM user_book "
                    "WHERE BookId = ? AND BorrowState = 0 AND BookingState > 0",
                    (bid,),
                ).fetchone()[0]
                conn.execute(
                    "INSERT INTO user_book (StudentId, BookId, BorrowTime, ReturnTime, BorrowState, BookingState) "
                    "VALUES (?, ?, ?, NULL, 0, ?)",
                    (sid, bid, today_str(), position),
                )
                conn.execute(
                    "UPDATE book SET NumBookinged = NumBookinged + 1, UpdateTime = CURRENT_TIMESTAMP "
                    "WHERE BookId = ?",
                    (bid,),
                )
        except DatabaseError:
            return False, "Reservation failed because of a database error. Please try again."
        log_operation("reserve", sid, f"book={bid} queue={position}")
        return True, f"Reservation successful for '{title}'. Your queue number is {position}."

    def cancel_reservation(self, student_id, book_id):
        """Cancel a waiting reservation and renumber the queue."""
        sid = clean_text(student_id)
        bid = clean_text(book_id)
        if not sid or not bid:
            return False, "Student ID and Book ID are required."
        try:
            with db_manager.transaction() as conn:
                row = conn.execute(
                    "SELECT RecordId FROM user_book WHERE StudentId = ? AND BookId = ? "
                    "AND BorrowState = 0 AND BookingState > 0",
                    (sid, bid),
                ).fetchone()
                if row is None:
                    return False, "You have no reservation for this book."
                remove_reservation_row(conn, row[0])
        except DatabaseError:
            return False, "Cancellation failed because of a database error."
        log_operation("cancel_reservation", sid, f"book={bid}")
        return True, "Your reservation has been cancelled."

    def get_user_records(self, student_id):
        """Return currently borrowed items, reservations and history for one user."""
        sid = clean_text(student_id)
        result = {"borrowing": [], "reservations": [], "history": []}
        if not sid:
            return result
        try:
            rows = db_manager.execute_query(
                "SELECT ub.RecordId, ub.BookId, b.BookName, ub.BorrowTime, ub.ReturnTime, "
                "ub.BorrowState, ub.BookingState FROM user_book ub JOIN book b ON b.BookId = ub.BookId "
                "WHERE ub.StudentId = ? ORDER BY ub.BorrowTime DESC, ub.RecordId DESC",
                (sid,),
            )
        except DatabaseError:
            return result
        for row in rows:
            if row["BorrowState"] == 1:
                result["borrowing"].append(_decorate_loan(row))
            elif row["BookingState"] > 0:
                row["QueueNumber"] = row["BookingState"]
                result["reservations"].append(row)
            else:
                result["history"].append(row)
        result["reservations"].sort(key=lambda r: (r["BookId"], r["QueueNumber"]))
        return result

    def get_active_loans(self):
        """Return every active loan with borrower name, due date and overdue flag."""
        try:
            rows = db_manager.execute_query(
                "SELECT ub.StudentId, u.Name, ub.BookId, b.BookName, ub.BorrowTime, ub.ReturnTime "
                "FROM user_book ub JOIN user u ON u.StudentId = ub.StudentId "
                "JOIN book b ON b.BookId = ub.BookId WHERE ub.BorrowState = 1 "
                "ORDER BY ub.BorrowTime, ub.RecordId"
            )
        except DatabaseError:
            return []
        return [_decorate_loan(row) for row in rows]

    def get_all_reservations(self):
        """Return every waiting reservation grouped by book and queue position."""
        try:
            return db_manager.execute_query(
                "SELECT ub.BookId, b.BookName, ub.BookingState AS QueueNumber, ub.StudentId, "
                "u.Name, ub.BorrowTime AS RequestDate FROM user_book ub "
                "JOIN book b ON b.BookId = ub.BookId JOIN user u ON u.StudentId = ub.StudentId "
                "WHERE ub.BorrowState = 0 AND ub.BookingState > 0 ORDER BY ub.BookId, ub.BookingState"
            )
        except DatabaseError:
            return []


borrow_service = BorrowService()
