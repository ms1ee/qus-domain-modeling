"""Circulation logic: borrowing, returning, reserving and circulation queries."""
from datetime import date, datetime, timedelta

from config.settings import DATE_FORMAT, LOAN_PERIOD_DAYS, MAX_BORROW_ADMIN, MAX_BORROW_USER
from models.entities import Book
from utils.database import BusinessError, DatabaseError, db_manager
from utils.logger import log_error, log_operation

GENERIC_DB_ERROR = "A database error occurred. Please try again later."


def _clean(value):
    return "" if value is None else str(value).strip()


def _today():
    return date.today()


def _fmt(day):
    return day.strftime(DATE_FORMAT)


def _parse(text):
    if not text:
        return None
    try:
        return datetime.strptime(str(text)[:10], DATE_FORMAT).date()
    except ValueError:
        return None


class BorrowService:
    """Borrowing, returning and reservation with transactional business rules."""

    # ----- borrow ------------------------------------------------------------
    def borrow_book(self, student_id, book_id):
        sid = _clean(student_id)
        bid = _clean(book_id)
        if not sid or not bid:
            return False, "Student ID and book ID are required."
        today = _fmt(_today())
        title = ""
        try:
            with db_manager.transaction() as tx:
                user = tx.one("SELECT * FROM user WHERE StudentId = ?", (sid,))
                if user is None:
                    raise BusinessError("Identity check failed: this student ID is not registered.")
                book = tx.one("SELECT * FROM book WHERE BookId = ?", (bid,))
                if book is None:
                    raise BusinessError("Book not found. Check the book ID.")
                title = book["BookName"]
                record = tx.one(
                    "SELECT * FROM user_book WHERE StudentId = ? AND BookId = ?", (sid, bid))
                if record and record["BorrowState"]:
                    raise BusinessError("Duplicate borrow: you have already borrowed this book.")
                queue_pos = int(record["BookingState"] or 0) if record else 0
                limit = MAX_BORROW_ADMIN if user["IsAdmin"] else MAX_BORROW_USER
                active = tx.one(
                    "SELECT COUNT(*) AS c FROM user_book WHERE StudentId = ? AND BorrowState = 1",
                    (sid,))["c"]
                if active >= limit:
                    raise BusinessError(
                        f"Borrowing limit reached: at most {limit} books can be borrowed at a time.")
                if book["NumCanBorrow"] <= 0:
                    raise BusinessError(
                        "Insufficient stock: no copies are available. You can reserve this book instead.")
                if not queue_pos and book["NumCanBorrow"] <= book["NumBookinged"]:
                    raise BusinessError(
                        "All available copies are held for users in the reservation queue. "
                        "You can reserve this book instead.")
                if queue_pos:
                    tx.update(
                        "UPDATE user_book SET BookingState = BookingState - 1 "
                        "WHERE BookId = ? AND BookingState > ?", (bid, queue_pos))
                tx.update(
                    "UPDATE book SET NumStorage = NumStorage - 1, NumCanBorrow = NumCanBorrow - 1, "
                    "NumBookinged = NumBookinged - ?, UpdateTime = datetime('now','localtime') "
                    "WHERE BookId = ?", (1 if queue_pos else 0, bid))
                if record:
                    tx.update(
                        "UPDATE user_book SET BorrowTime = ?, ReturnTime = NULL, BorrowState = 1, "
                        "BookingState = 0, UpdateTime = datetime('now','localtime') "
                        "WHERE StudentId = ? AND BookId = ?", (today, sid, bid))
                else:
                    tx.update(
                        "INSERT INTO user_book (StudentId, BookId, BorrowTime, ReturnTime, "
                        "BorrowState, BookingState) VALUES (?, ?, ?, NULL, 1, 0)", (sid, bid, today))
        except BusinessError as exc:
            return False, str(exc)
        except DatabaseError as exc:
            log_error("borrow", str(exc))
            return False, GENERIC_DB_ERROR
        due = _fmt(_today() + timedelta(days=LOAN_PERIOD_DAYS))
        log_operation("borrow", sid, f"book={bid} due={due}")
        return True, f"Borrow successful: '{title}' (ID {bid}). Due date: {due}."

    # ----- return ------------------------------------------------------------
    def return_book(self, student_id, book_id):
        sid = _clean(student_id)
        bid = _clean(book_id)
        if not sid or not bid:
            return False, "Student ID and book ID are required."
        today = _fmt(_today())
        days_out = 0
        next_student = None
        next_position = None
        try:
            with db_manager.transaction() as tx:
                record = tx.one(
                    "SELECT * FROM user_book WHERE StudentId = ? AND BookId = ? AND BorrowState = 1",
                    (sid, bid))
                if record is None:
                    raise BusinessError("No active loan found for this student and book.")
                borrow_date = _parse(record["BorrowTime"])
                if borrow_date is not None:
                    days_out = (_today() - borrow_date).days
                tx.update(
                    "UPDATE user_book SET BorrowState = 0, ReturnTime = ?, "
                    "UpdateTime = datetime('now','localtime') WHERE StudentId = ? AND BookId = ?",
                    (today, sid, bid))
                tx.update(
                    "UPDATE book SET NumStorage = NumStorage + 1, NumCanBorrow = NumCanBorrow + 1, "
                    "UpdateTime = datetime('now','localtime') WHERE BookId = ?", (bid,))
                nxt = tx.one(
                    "SELECT StudentId, BookingState FROM user_book WHERE BookId = ? "
                    "AND BookingState > 0 ORDER BY BookingState LIMIT 1", (bid,))
                if nxt is not None:
                    next_student = nxt["StudentId"]
                    next_position = nxt["BookingState"]
        except BusinessError as exc:
            return False, str(exc)
        except DatabaseError as exc:
            log_error("return", str(exc))
            return False, GENERIC_DB_ERROR
        parts = [f"Return successful. Return date: {today}."]
        if days_out > LOAN_PERIOD_DAYS:
            parts.append(f"The book was returned {days_out - LOAN_PERIOD_DAYS} day(s) overdue.")
        if next_student is not None:
            parts.append(
                f"Reservation queue: student {next_student} (queue position {next_position}) "
                "has been notified that the book is available.")
            log_operation("notify_reserver", next_student, f"book={bid} available")
        log_operation("return", sid, f"book={bid}")
        return True, " ".join(parts)

    # ----- reserve -----------------------------------------------------------
    def reserve_book(self, student_id, book_id):
        sid = _clean(student_id)
        bid = _clean(book_id)
        if not sid or not bid:
            return False, "Student ID and book ID are required."
        today = _fmt(_today())
        position = 0
        try:
            with db_manager.transaction() as tx:
                user = tx.one("SELECT StudentId FROM user WHERE StudentId = ?", (sid,))
                if user is None:
                    raise BusinessError("Identity check failed: this student ID is not registered.")
                book = tx.one("SELECT * FROM book WHERE BookId = ?", (bid,))
                if book is None:
                    raise BusinessError("Book not found. Check the book ID.")
                record = tx.one(
                    "SELECT * FROM user_book WHERE StudentId = ? AND BookId = ?", (sid, bid))
                if record and record["BorrowState"]:
                    raise BusinessError("You have already borrowed this book. Return it before reserving again.")
                if record and record["BookingState"]:
                    raise BusinessError(
                        f"You are already in the reservation queue (position {record['BookingState']}).")
                if book["NumCanBorrow"] > book["NumBookinged"]:
                    raise BusinessError("Copies are currently available. Please borrow the book directly.")
                if book["NumBookinged"] >= book["NumStorage"]:
                    raise BusinessError(
                        "The reservation queue is full (reservations cannot exceed the stock quantity).")
                position = book["NumBookinged"] + 1
                if record:
                    tx.update(
                        "UPDATE user_book SET BorrowTime = ?, ReturnTime = NULL, BorrowState = 0, "
                        "BookingState = ?, UpdateTime = datetime('now','localtime') "
                        "WHERE StudentId = ? AND BookId = ?", (today, position, sid, bid))
                else:
                    tx.update(
                        "INSERT INTO user_book (StudentId, BookId, BorrowTime, ReturnTime, "
                        "BorrowState, BookingState) VALUES (?, ?, ?, NULL, 0, ?)",
                        (sid, bid, today, position))
                tx.update(
                    "UPDATE book SET NumBookinged = NumBookinged + 1, "
                    "UpdateTime = datetime('now','localtime') WHERE BookId = ?", (bid,))
        except BusinessError as exc:
            return False, str(exc)
        except DatabaseError as exc:
            log_error("reserve", str(exc))
            return False, GENERIC_DB_ERROR
        log_operation("reserve", sid, f"book={bid} queue={position}")
        return True, f"Reservation successful. Your queue number is {position}."

    # ----- queries -----------------------------------------------------------
    def get_user_circulation(self, student_id):
        """Return {'borrowed': [...], 'reserved': [...], 'history': [...]} or None on error."""
        sid = _clean(student_id)
        result = {"borrowed": [], "reserved": [], "history": []}
        try:
            rows = db_manager.execute_query(
                "SELECT u.BookId, b.BookName, u.BorrowTime, u.ReturnTime, u.BorrowState, u.BookingState "
                "FROM user_book u JOIN book b ON b.BookId = u.BookId "
                "WHERE u.StudentId = ? ORDER BY u.BorrowTime DESC, u.BookId", (sid,))
        except DatabaseError as exc:
            log_error("user_circulation", str(exc))
            return None
        for row in rows:
            if row["BorrowState"]:
                start = _parse(row["BorrowTime"])
                due = start + timedelta(days=LOAN_PERIOD_DAYS) if start else None
                result["borrowed"].append({
                    "book_id": row["BookId"],
                    "book_name": row["BookName"],
                    "borrow_time": row["BorrowTime"],
                    "due_date": _fmt(due) if due else "-",
                    "overdue": bool(due and _today() > due),
                })
            elif row["BookingState"] and row["BookingState"] > 0:
                result["reserved"].append({
                    "book_id": row["BookId"],
                    "book_name": row["BookName"],
                    "queue_number": row["BookingState"],
                })
            elif row["ReturnTime"]:
                result["history"].append({
                    "book_id": row["BookId"],
                    "book_name": row["BookName"],
                    "borrow_time": row["BorrowTime"],
                    "return_time": row["ReturnTime"],
                })
        return result

    def get_active_loans(self):
        """All currently borrowed items with due dates and overdue flags."""
        try:
            rows = db_manager.execute_query(
                "SELECT u.StudentId, us.Name, u.BookId, b.BookName, u.BorrowTime "
                "FROM user_book u JOIN user us ON us.StudentId = u.StudentId "
                "JOIN book b ON b.BookId = u.BookId WHERE u.BorrowState = 1 "
                "ORDER BY u.BorrowTime, u.StudentId")
        except DatabaseError as exc:
            log_error("active_loans", str(exc))
            return None
        loans = []
        for row in rows:
            start = _parse(row["BorrowTime"])
            due = start + timedelta(days=LOAN_PERIOD_DAYS) if start else None
            loans.append({
                "student_id": row["StudentId"],
                "name": row["Name"],
                "book_id": row["BookId"],
                "book_name": row["BookName"],
                "borrow_time": row["BorrowTime"],
                "due_date": _fmt(due) if due else "-",
                "overdue": bool(due and _today() > due),
            })
        return loans

    def get_reservations(self):
        """All pending reservations ordered by book and queue position."""
        try:
            rows = db_manager.execute_query(
                "SELECT u.BookId, b.BookName, u.StudentId, us.Name, u.BookingState "
                "FROM user_book u JOIN book b ON b.BookId = u.BookId "
                "JOIN user us ON us.StudentId = u.StudentId "
                "WHERE u.BookingState > 0 ORDER BY u.BookId, u.BookingState")
        except DatabaseError as exc:
            log_error("reservations", str(exc))
            return None
        return [dict(row) for row in rows]

    def get_book_status(self, book_id):
        """Return {'book': Book, 'records': [...]} or None when the book does not exist."""
        bid = _clean(book_id)
        try:
            book_rows = db_manager.execute_query("SELECT * FROM book WHERE BookId = ?", (bid,))
            if not book_rows:
                return None
            records = db_manager.execute_query(
                "SELECT u.StudentId, us.Name, u.BorrowTime, u.ReturnTime, u.BorrowState, u.BookingState "
                "FROM user_book u JOIN user us ON us.StudentId = u.StudentId "
                "WHERE u.BookId = ? ORDER BY u.BorrowState DESC, u.BookingState, u.StudentId", (bid,))
        except DatabaseError as exc:
            log_error("book_status", str(exc))
            return None
        return {"book": Book.from_row(book_rows[0]), "records": records}


borrow_service = BorrowService()
