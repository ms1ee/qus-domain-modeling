"""Circulation service: borrowing, returning and reservation queue management."""
from datetime import date, timedelta

from config.settings import LOAN_PERIOD_DAYS, MAX_BORROW_LIMIT
from services.auth_service import auth_service
from utils.database import BusinessRuleError, DatabaseError, FRIENDLY_DB_ERROR, db_manager
from utils.logger import log_operation


def _today():
    return date.today().isoformat()


def _due_date(borrow_time):
    try:
        start = date.fromisoformat(str(borrow_time)[:10])
    except ValueError:
        return ""
    return (start + timedelta(days=LOAN_PERIOD_DAYS)).isoformat()


def _enrich_loan(row):
    item = dict(row)
    item["dueDate"] = _due_date(row["BorrowTime"])
    item["overdue"] = bool(item["dueDate"]) and row["BorrowState"] == 1 and item["dueDate"] < _today()
    return item


def _clean(value):
    return "" if value is None else str(value).strip()


class BorrowService:
    """Borrowing, returning and reserving books with transactional integrity.

    Inventory model: NumStorage is the number of copies currently in stock
    (decreased by a borrow, increased by a return); NumCanBorrow mirrors the
    available copies; NumBookinged is the length of the reservation queue,
    which may not exceed the number of copies currently on loan.
    """

    def borrow_book(self, student_id, book_id):
        sid = _clean(student_id)
        bid = _clean(book_id)
        if not sid or not bid:
            return False, "Student ID and book ID are required."
        today = _today()
        try:
            with db_manager.transaction() as conn:
                if conn.execute("SELECT 1 FROM user WHERE StudentId = ?", (sid,)).fetchone() is None:
                    raise BusinessRuleError("User account not found.")
                book = conn.execute(
                    "SELECT BookName, NumCanBorrow FROM book WHERE BookId = ?", (bid,)
                ).fetchone()
                if book is None:
                    raise BusinessRuleError("Book not found. Please check the book ID.")
                title = book["BookName"]
                if book["NumCanBorrow"] <= 0:
                    raise BusinessRuleError(
                        f"Insufficient stock: '{title}' has no copies available. You may reserve it instead."
                    )
                duplicate = conn.execute(
                    "SELECT 1 FROM user_book WHERE StudentId = ? AND BookId = ? AND BorrowState = 1",
                    (sid, bid),
                ).fetchone()
                if duplicate is not None:
                    raise BusinessRuleError("You already have this book on loan.")
                active = conn.execute(
                    "SELECT COUNT(*) AS c FROM user_book WHERE StudentId = ? AND BorrowState = 1", (sid,)
                ).fetchone()["c"]
                if active >= MAX_BORROW_LIMIT:
                    raise BusinessRuleError(
                        f"Borrowing limit reached ({MAX_BORROW_LIMIT} books). Return a book before borrowing again."
                    )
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
        except BusinessRuleError as exc:
            return False, str(exc)
        except DatabaseError:
            return False, FRIENDLY_DB_ERROR
        log_operation("BORROW", sid, f"book={bid}")
        return True, (f"'{title}' borrowed successfully. Borrow date: {today}; "
                      f"due date: {_due_date(today)}.")

    def return_book(self, student_id, book_id):
        sid = _clean(student_id)
        bid = _clean(book_id)
        if not sid or not bid:
            return False, "Student ID and book ID are required."
        today = _today()
        notified = None
        try:
            with db_manager.transaction() as conn:
                loan = conn.execute(
                    "SELECT RecordId FROM user_book WHERE StudentId = ? AND BookId = ? AND BorrowState = 1 "
                    "ORDER BY BorrowTime, RecordId LIMIT 1",
                    (sid, bid),
                ).fetchone()
                if loan is None:
                    raise BusinessRuleError("No active loan of this book was found under your account.")
                book = conn.execute("SELECT BookName FROM book WHERE BookId = ?", (bid,)).fetchone()
                title = book["BookName"] if book else bid
                conn.execute(
                    "UPDATE user_book SET BorrowState = 0, ReturnTime = ?, UpdateTime = CURRENT_TIMESTAMP "
                    "WHERE RecordId = ?",
                    (today, loan["RecordId"]),
                )
                conn.execute(
                    "UPDATE book SET NumStorage = NumStorage + 1, NumCanBorrow = NumCanBorrow + 1, "
                    "UpdateTime = CURRENT_TIMESTAMP WHERE BookId = ?",
                    (bid,),
                )
                head = conn.execute(
                    "SELECT RecordId, StudentId FROM user_book WHERE BookId = ? AND BookingState > 0 "
                    "ORDER BY BookingState LIMIT 1",
                    (bid,),
                ).fetchone()
                if head is not None:
                    conn.execute("UPDATE user_book SET BookingState = 0 WHERE RecordId = ?", (head["RecordId"],))
                    conn.execute(
                        "UPDATE user_book SET BookingState = BookingState - 1 "
                        "WHERE BookId = ? AND BookingState > 0",
                        (bid,),
                    )
                    conn.execute(
                        "UPDATE book SET NumBookinged = NumBookinged - 1 WHERE BookId = ?", (bid,)
                    )
                    notified = head["StudentId"]
        except BusinessRuleError as exc:
            return False, str(exc)
        except DatabaseError:
            return False, FRIENDLY_DB_ERROR
        log_operation("RETURN", sid, f"book={bid}")
        message = f"'{title}' returned successfully on {today}. The book is back in stock."
        if notified:
            log_operation("RESERVATION_NOTIFY", notified, f"book={bid} available")
            message += f" Reservation queue: student {notified} is first in line and has been notified."
        return True, message

    def reserve_book(self, student_id, book_id):
        sid = _clean(student_id)
        bid = _clean(book_id)
        if not sid or not bid:
            return False, "Student ID and book ID are required."
        today = _today()
        try:
            with db_manager.transaction() as conn:
                if conn.execute("SELECT 1 FROM user WHERE StudentId = ?", (sid,)).fetchone() is None:
                    raise BusinessRuleError("User account not found.")
                book = conn.execute(
                    "SELECT BookName, NumStorage, NumCanBorrow, NumBookinged FROM book WHERE BookId = ?",
                    (bid,),
                ).fetchone()
                if book is None:
                    raise BusinessRuleError("Book not found. Please check the book ID.")
                title = book["BookName"]
                on_loan = conn.execute(
                    "SELECT 1 FROM user_book WHERE StudentId = ? AND BookId = ? AND BorrowState = 1",
                    (sid, bid),
                ).fetchone()
                if on_loan is not None:
                    raise BusinessRuleError("You already have this book on loan; no reservation is needed.")
                existing = conn.execute(
                    "SELECT BookingState FROM user_book WHERE StudentId = ? AND BookId = ? AND BookingState > 0",
                    (sid, bid),
                ).fetchone()
                if existing is not None:
                    raise BusinessRuleError(
                        f"You already hold queue position {existing['BookingState']} for this book."
                    )
                if book["NumCanBorrow"] > 0:
                    raise BusinessRuleError("This book is currently in stock. Please borrow it directly.")
                copies_out = conn.execute(
                    "SELECT COUNT(*) AS c FROM user_book WHERE BookId = ? AND BorrowState = 1", (bid,)
                ).fetchone()["c"]
                if copies_out == 0:
                    raise BusinessRuleError("No copies of this book are on loan, so it cannot be reserved.")
                if book["NumBookinged"] >= copies_out:
                    raise BusinessRuleError("The reservation queue for this book is full.")
                position = book["NumBookinged"] + 1
                conn.execute(
                    "INSERT INTO user_book (StudentId, BookId, BorrowTime, ReturnTime, BorrowState, BookingState) "
                    "VALUES (?, ?, ?, NULL, 0, ?)",
                    (sid, bid, today, position),
                )
                conn.execute(
                    "UPDATE book SET NumBookinged = NumBookinged + 1, UpdateTime = CURRENT_TIMESTAMP "
                    "WHERE BookId = ?",
                    (bid,),
                )
        except BusinessRuleError as exc:
            return False, str(exc)
        except DatabaseError:
            return False, FRIENDLY_DB_ERROR
        log_operation("RESERVE", sid, f"book={bid} queue={position}")
        return True, f"Reservation successful for '{title}'. Your queue number is {position}."

    def get_user_circulation(self, student_id):
        """Return the user's current loans, reservations and history."""
        sid = _clean(student_id)
        try:
            rows = db_manager.execute_query(
                "SELECT u.*, b.BookName AS BookName FROM user_book u "
                "JOIN book b ON b.BookId = u.BookId WHERE u.StudentId = ? "
                "ORDER BY u.BorrowTime DESC, u.RecordId DESC",
                (sid,),
            )
        except DatabaseError:
            rows = []
        current = [_enrich_loan(r) for r in rows if r["BorrowState"] == 1]
        reservations = sorted(
            [dict(r) for r in rows if r["BorrowState"] == 0 and r["BookingState"] > 0],
            key=lambda r: r["BookingState"],
        )
        history = [dict(r) for r in rows if r["BorrowState"] == 0 and r["BookingState"] == 0]
        return {"current": current, "reservations": reservations, "history": history}

    def get_book_circulation(self, book_id):
        """Return active loans and reservation queue for a book."""
        bid = _clean(book_id)
        try:
            rows = db_manager.execute_query(
                "SELECT u.*, us.Name AS UserName FROM user_book u "
                "JOIN user us ON us.StudentId = u.StudentId "
                "WHERE u.BookId = ? AND (u.BorrowState = 1 OR u.BookingState > 0) "
                "ORDER BY u.BorrowState DESC, u.BookingState, u.BorrowTime",
                (bid,),
            )
        except DatabaseError:
            return {"loans": [], "reservations": []}
        loans = [_enrich_loan(r) for r in rows if r["BorrowState"] == 1]
        reservations = sorted(
            [dict(r) for r in rows if r["BorrowState"] == 0 and r["BookingState"] > 0],
            key=lambda r: r["BookingState"],
        )
        return {"loans": loans, "reservations": reservations}

    def get_all_active_loans(self):
        try:
            rows = db_manager.execute_query(
                "SELECT u.*, us.Name AS UserName, b.BookName AS BookName FROM user_book u "
                "JOIN user us ON us.StudentId = u.StudentId JOIN book b ON b.BookId = u.BookId "
                "WHERE u.BorrowState = 1 ORDER BY u.BorrowTime, u.RecordId"
            )
        except DatabaseError:
            return []
        return [_enrich_loan(r) for r in rows]

    def get_overdue_loans(self):
        return [loan for loan in self.get_all_active_loans() if loan["overdue"]]

    def get_reservation_queue(self, book_id):
        bid = _clean(book_id)
        try:
            rows = db_manager.execute_query(
                "SELECT u.*, us.Name AS UserName FROM user_book u "
                "JOIN user us ON us.StudentId = u.StudentId "
                "WHERE u.BookId = ? AND u.BookingState > 0 ORDER BY u.BookingState",
                (bid,),
            )
        except DatabaseError:
            return []
        return [dict(r) for r in rows]

    def get_circulation_frequency(self, limit=None):
        """Books sorted by how many circulation records they have (most first)."""
        sql = (
            "SELECT b.BookId AS bookId, b.BookName AS bookName, COUNT(u.RecordId) AS times "
            "FROM book b LEFT JOIN user_book u ON u.BookId = b.BookId "
            "GROUP BY b.BookId, b.BookName ORDER BY times DESC, b.BookName"
        )
        params = ()
        if limit:
            sql += " LIMIT ?"
            params = (int(limit),)
        try:
            return db_manager.execute_query(sql, params)
        except DatabaseError:
            return []

    def count_active_loans(self):
        return db_manager.scalar("SELECT COUNT(*) AS c FROM user_book WHERE BorrowState = 1")

    def count_pending_reservations(self):
        return db_manager.scalar("SELECT COUNT(*) AS c FROM user_book WHERE BookingState > 0")


borrow_service = BorrowService()
