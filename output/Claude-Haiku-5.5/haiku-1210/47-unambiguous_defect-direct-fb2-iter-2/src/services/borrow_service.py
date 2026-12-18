"""Circulation service: borrowing, returning, reservation queues and loan queries."""
from datetime import date, timedelta

from config.settings import BORROW_LIMITS, LOAN_PERIOD_DAYS
from services.auth_service import auth_service
from utils.database import DatabaseError, db_manager
from utils.logger import log_operation


def _clean(value):
    return "" if value is None else str(value).strip()


def _actor():
    user = auth_service.current_user
    return user["StudentId"] if user else "system"


def due_date_for(borrow_time):
    """Due date = borrow date + loan period. Returns a date or None."""
    try:
        return date.fromisoformat(str(borrow_time)) + timedelta(days=LOAN_PERIOD_DAYS)
    except ValueError:
        return None


def _annotate(row, today):
    """Add DueDate and Status fields to a user_book row (dict)."""
    data = dict(row)
    if data.get("BorrowState") == 1:
        due = due_date_for(data.get("BorrowTime"))
        data["DueDate"] = due.isoformat() if due else ""
        data["Status"] = "Overdue" if due and today > due else "Borrowed"
    elif data.get("BookingState"):
        data["DueDate"] = ""
        data["Status"] = f"Reserved (queue {data['BookingState']})"
    else:
        data["DueDate"] = ""
        data["Status"] = "Returned"
    return data


def remove_reservation_on(conn, student_id, book_id):
    """Remove a reservation inside an open transaction and shift the queue behind it."""
    rows = db_manager.query_on(
        conn,
        "SELECT BookingState FROM user_book WHERE StudentId = ? AND BookId = ?",
        (student_id, book_id),
    )
    if not rows or not rows[0]["BookingState"]:
        return False
    position = int(rows[0]["BookingState"])
    db_manager.update_on(
        conn,
        "UPDATE user_book SET BookingState = 0, UpdateTime = CURRENT_TIMESTAMP "
        "WHERE StudentId = ? AND BookId = ?",
        (student_id, book_id),
    )
    db_manager.update_on(
        conn,
        "UPDATE user_book SET BookingState = BookingState - 1, UpdateTime = CURRENT_TIMESTAMP "
        "WHERE BookId = ? AND BookingState > ?",
        (book_id, position),
    )
    db_manager.update_on(
        conn,
        "UPDATE book SET NumBookinged = CASE WHEN NumBookinged > 0 THEN NumBookinged - 1 ELSE 0 END, "
        "UpdateTime = CURRENT_TIMESTAMP WHERE BookId = ?",
        (book_id,),
    )
    return True


class BorrowService:
    """Business rules for loans, returns and reservations."""

    @staticmethod
    def _get_record(conn, student_id, book_id):
        rows = db_manager.query_on(
            conn,
            "SELECT * FROM user_book WHERE StudentId = ? AND BookId = ?",
            (student_id, book_id),
        )
        return rows[0] if rows else None

    @staticmethod
    def _count_active_loans(conn, student_id):
        rows = db_manager.query_on(
            conn,
            "SELECT COUNT(*) AS cnt FROM user_book WHERE StudentId = ? AND BorrowState = 1",
            (student_id,),
        )
        return int(rows[0]["cnt"])

    @staticmethod
    def _queue_ahead(conn, book_id, position):
        """Number of reservations that must be served before this position."""
        if position > 0:
            rows = db_manager.query_on(
                conn,
                "SELECT COUNT(*) AS cnt FROM user_book WHERE BookId = ? AND BookingState > 0 AND BookingState < ?",
                (book_id, position),
            )
        else:
            rows = db_manager.query_on(
                conn,
                "SELECT COUNT(*) AS cnt FROM user_book WHERE BookId = ? AND BookingState > 0",
                (book_id,),
            )
        return int(rows[0]["cnt"])

    def borrow_book(self, student_id, book_id):
        """Borrow a book. Returns (success, message)."""
        # Authentication check: a user must be logged in and may only borrow for their own account.
        current = auth_service.current_user
        if current is None:
            return False, "Authentication required: please log in before borrowing books."
        sid = _clean(student_id)
        bid = _clean(book_id)
        if current["StudentId"] != sid:
            return False, "Identity verification failed: you can only borrow books for your own account."
        if not sid or not bid:
            return False, "Student ID and Book ID are required."
        today = date.today()
        try:
            with db_manager.transaction() as conn:
                users = db_manager.query_on(
                    conn, "SELECT StudentId, Name, IsAdmin FROM user WHERE StudentId = ?", (sid,)
                )
                if not users:
                    return False, "Identity verification failed: this student ID is not registered."
                user = users[0]
                books = db_manager.query_on(
                    conn, "SELECT BookId, BookName, NumCanBorrow FROM book WHERE BookId = ?", (bid,)
                )
                if not books:
                    return False, f"Book '{bid}' does not exist."
                book = books[0]
                rec = self._get_record(conn, sid, bid)
                if rec and rec["BorrowState"] == 1:
                    return False, f"Duplicate borrowing: you already have '{book['BookName']}' on loan."
                limit = BORROW_LIMITS["admin"] if int(user["IsAdmin"] or 0) == 1 else BORROW_LIMITS["user"]
                active = self._count_active_loans(conn, sid)
                if active >= limit:
                    return False, (f"Borrowing limit reached: {active}/{limit} books on loan. "
                                   "Return a book before borrowing another.")
                my_pos = int(rec["BookingState"] or 0) if rec else 0
                ahead = self._queue_ahead(conn, bid, my_pos)
                available = int(book["NumCanBorrow"] or 0)
                if available <= ahead:
                    if available <= 0:
                        return False, (f"Insufficient stock: '{book['BookName']}' is out of stock. "
                                       "Use 'Reserve a book' to join the queue.")
                    return False, (f"All available copies of '{book['BookName']}' are reserved for users "
                                   "ahead of you. Use 'Reserve a book' to join the queue.")
                if my_pos > 0:
                    remove_reservation_on(conn, sid, bid)
                db_manager.update_on(
                    conn,
                    "UPDATE book SET NumCanBorrow = NumCanBorrow - 1, UpdateTime = CURRENT_TIMESTAMP WHERE BookId = ?",
                    (bid,),
                )
                if rec:
                    db_manager.update_on(
                        conn,
                        "UPDATE user_book SET BorrowState = 1, BorrowTime = ?, ReturnTime = NULL, "
                        "BookingState = 0, UpdateTime = CURRENT_TIMESTAMP WHERE StudentId = ? AND BookId = ?",
                        (today.isoformat(), sid, bid),
                    )
                else:
                    db_manager.update_on(
                        conn,
                        "INSERT INTO user_book (StudentId, BookId, BorrowTime, ReturnTime, BorrowState, BookingState) "
                        "VALUES (?, ?, ?, NULL, 1, 0)",
                        (sid, bid, today.isoformat()),
                    )
                due = today + timedelta(days=LOAN_PERIOD_DAYS)
                log_operation("BORROW", sid, f"book={bid}")
                return True, (f"Borrow successful! '{book['BookName']}' (ID {bid}) is on loan to {sid}.\n"
                              f"  Borrow date: {today.isoformat()}  Due date: {due.isoformat()} "
                              f"(loan period {LOAN_PERIOD_DAYS} days).")
        except DatabaseError as exc:
            return False, str(exc)

    def return_book(self, student_id, book_id):
        """Return a borrowed book. Returns (success, message)."""
        sid = _clean(student_id)
        bid = _clean(book_id)
        if not sid or not bid:
            return False, "Student ID and Book ID are required."
        today = date.today()
        try:
            with db_manager.transaction() as conn:
                rec = self._get_record(conn, sid, bid)
                if not rec or rec["BorrowState"] != 1:
                    return False, "Return failed: you do not have this book on loan."
                books = db_manager.query_on(conn, "SELECT BookName FROM book WHERE BookId = ?", (bid,))
                if not books:
                    return False, "Return failed: the book record no longer exists."
                db_manager.update_on(
                    conn,
                    "UPDATE user_book SET BorrowState = 0, ReturnTime = ?, BookingState = 0, "
                    "UpdateTime = CURRENT_TIMESTAMP WHERE StudentId = ? AND BookId = ?",
                    (today.isoformat(), sid, bid),
                )
                db_manager.update_on(
                    conn,
                    "UPDATE book SET NumCanBorrow = MIN(NumCanBorrow + 1, NumStorage), "
                    "UpdateTime = CURRENT_TIMESTAMP WHERE BookId = ?",
                    (bid,),
                )
                next_rows = db_manager.query_on(
                    conn,
                    "SELECT ub.StudentId AS StudentId, u.Name AS Name FROM user_book ub "
                    "JOIN user u ON u.StudentId = ub.StudentId "
                    "WHERE ub.BookId = ? AND ub.BookingState = 1",
                    (bid,),
                )
                due = due_date_for(rec["BorrowTime"])
                msg = (f"Return successful! '{books[0]['BookName']}' (ID {bid}) returned on "
                       f"{today.isoformat()}.")
                if due and today > due:
                    msg += f" Note: the book was returned after its due date ({due.isoformat()})."
                if next_rows:
                    nxt = next_rows[0]
                    msg += (f"\n  Notice: the next reader in the queue is {nxt['Name']} "
                            f"({nxt['StudentId']}); they may now borrow this book.")
                log_operation("RETURN", sid, f"book={bid}")
                return True, msg
        except DatabaseError as exc:
            return False, str(exc)

    def reserve_book(self, student_id, book_id):
        """Join the reservation queue for an out-of-stock book. Returns (success, message)."""
        sid = _clean(student_id)
        bid = _clean(book_id)
        if not sid or not bid:
            return False, "Student ID and Book ID are required."
        today = date.today()
        try:
            with db_manager.transaction() as conn:
                if not db_manager.query_on(conn, "SELECT StudentId FROM user WHERE StudentId = ?", (sid,)):
                    return False, "Identity verification failed: this student ID is not registered."
                books = db_manager.query_on(
                    conn,
                    "SELECT BookId, BookName, NumStorage, NumCanBorrow, NumBookinged FROM book WHERE BookId = ?",
                    (bid,),
                )
                if not books:
                    return False, f"Book '{bid}' does not exist."
                book = books[0]
                rec = self._get_record(conn, sid, bid)
                if rec and rec["BorrowState"] == 1:
                    return False, "You already have this book on loan; a reservation is not needed."
                if rec and rec["BookingState"]:
                    return False, f"You are already in the reservation queue (queue number {rec['BookingState']})."
                if int(book["NumCanBorrow"] or 0) > 0:
                    return False, "The book is currently available. Please borrow it directly."
                total = int(book["NumStorage"] or 0)
                reserved = int(book["NumBookinged"] or 0)
                if reserved >= total:
                    return False, f"The reservation queue is full ({reserved} reservations for {total} copies)."
                max_row = db_manager.query_on(
                    conn,
                    "SELECT COALESCE(MAX(BookingState), 0) AS mx FROM user_book WHERE BookId = ?",
                    (bid,),
                )
                position = int(max_row[0]["mx"]) + 1
                db_manager.update_on(
                    conn,
                    "UPDATE book SET NumBookinged = NumBookinged + 1, UpdateTime = CURRENT_TIMESTAMP WHERE BookId = ?",
                    (bid,),
                )
                if rec:
                    db_manager.update_on(
                        conn,
                        "UPDATE user_book SET BookingState = ?, UpdateTime = CURRENT_TIMESTAMP "
                        "WHERE StudentId = ? AND BookId = ?",
                        (position, sid, bid),
                    )
                else:
                    db_manager.update_on(
                        conn,
                        "INSERT INTO user_book (StudentId, BookId, BorrowTime, ReturnTime, BorrowState, BookingState) "
                        "VALUES (?, ?, ?, NULL, 0, ?)",
                        (sid, bid, today.isoformat(), position),
                    )
                log_operation("RESERVE", sid, f"book={bid} queue={position}")
                return True, (f"Reservation successful! '{book['BookName']}' (ID {bid}): "
                              f"your queue number is {position}. You will be notified when a copy is returned.")
        except DatabaseError as exc:
            return False, str(exc)

    def cancel_reservation(self, student_id, book_id):
        """Cancel a pending reservation. Returns (success, message)."""
        sid = _clean(student_id)
        bid = _clean(book_id)
        try:
            with db_manager.transaction() as conn:
                rec = self._get_record(conn, sid, bid)
                if not rec or not rec["BookingState"]:
                    return False, "You have no pending reservation for this book."
                remove_reservation_on(conn, sid, bid)
                if rec["ReturnTime"] is None:
                    # Reservation-only record with no borrowing history: remove it.
                    db_manager.update_on(
                        conn, "DELETE FROM user_book WHERE StudentId = ? AND BookId = ?", (sid, bid)
                    )
                log_operation("CANCEL_RESERVATION", sid, f"book={bid}")
                return True, f"Your reservation for book {bid} has been cancelled."
        except DatabaseError as exc:
            return False, str(exc)

    def get_user_records(self, student_id):
        """Return {'borrowed', 'reservations', 'history'} lists, or None on error."""
        sid = _clean(student_id)
        try:
            rows = db_manager.execute_query(
                "SELECT ub.StudentId, ub.BookId, ub.BorrowTime, ub.ReturnTime, ub.BorrowState, "
                "ub.BookingState, b.BookName FROM user_book ub "
                "LEFT JOIN book b ON b.BookId = ub.BookId "
                "WHERE ub.StudentId = ? ORDER BY ub.BorrowTime DESC, ub.BookId",
                (sid,),
            )
        except DatabaseError:
            return None
        today = date.today()
        annotated = [_annotate(r, today) for r in rows]
        return {
            "borrowed": [r for r in annotated if r["BorrowState"] == 1],
            "reservations": [r for r in annotated if r["BookingState"]],
            "history": [r for r in annotated
                        if r["BorrowState"] != 1 and not r["BookingState"] and r["ReturnTime"]],
        }

    def get_book_status(self, book_id):
        """Return book details, active loans and the reservation queue, or None."""
        bid = _clean(book_id)
        today = date.today()
        try:
            books = db_manager.execute_query("SELECT * FROM book WHERE BookId = ?", (bid,))
            if not books:
                return None
            loans = db_manager.execute_query(
                "SELECT ub.StudentId, u.Name, ub.BorrowTime, ub.ReturnTime, ub.BorrowState, ub.BookingState "
                "FROM user_book ub JOIN user u ON u.StudentId = ub.StudentId "
                "WHERE ub.BookId = ? AND ub.BorrowState = 1 ORDER BY ub.BorrowTime",
                (bid,),
            )
            queue = db_manager.execute_query(
                "SELECT ub.BookingState, ub.StudentId, u.Name FROM user_book ub "
                "JOIN user u ON u.StudentId = ub.StudentId "
                "WHERE ub.BookId = ? AND ub.BookingState > 0 ORDER BY ub.BookingState",
                (bid,),
            )
        except DatabaseError:
            return None
        return {
            "book": books[0],
            "loans": [_annotate(r, today) for r in loans],
            "queue": queue,
        }

    def list_active_loans(self, overdue_only=False):
        """All current loans with names and status. Returns a list (empty on error)."""
        try:
            rows = db_manager.execute_query(
                "SELECT ub.StudentId, u.Name, ub.BookId, b.BookName, ub.BorrowTime, ub.ReturnTime, "
                "ub.BorrowState, ub.BookingState FROM user_book ub "
                "JOIN user u ON u.StudentId = ub.StudentId JOIN book b ON b.BookId = ub.BookId "
                "WHERE ub.BorrowState = 1 ORDER BY ub.BorrowTime, ub.StudentId"
            )
        except DatabaseError:
            return []
        today = date.today()
        result = [_annotate(r, today) for r in rows]
        if overdue_only:
            result = [r for r in result if r["Status"] == "Overdue"]
        return result

    def list_reservation_queues(self):
        """All pending reservations ordered by book and queue position."""
        try:
            return db_manager.execute_query(
                "SELECT ub.BookId, b.BookName, ub.BookingState, ub.StudentId, u.Name "
                "FROM user_book ub JOIN user u ON u.StudentId = ub.StudentId "
                "JOIN book b ON b.BookId = ub.BookId "
                "WHERE ub.BookingState > 0 ORDER BY ub.BookId, ub.BookingState"
            )
        except DatabaseError:
            return []


borrow_service = BorrowService()
