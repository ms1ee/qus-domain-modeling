"""Circulation service: borrowing, returning, reserving and circulation queries."""
from datetime import date, timedelta

from config.settings import LOAN_PERIOD_DAYS, MAX_BORROW_LIMIT
from services.auth_service import auth_service
from services.book_service import book_service
from services.user_service import user_service
from utils.database import db_failure, db_manager, guarded
from utils.logger import current_actor, log_operation

_CIRC_SELECT = (
    "SELECT ub.rowid AS record_id, ub.StudentId AS student_id, ub.BookId AS book_id, "
    "b.BookName AS title, ub.BorrowTime AS borrow_time, ub.ReturnTime AS return_time, "
    "ub.BorrowState AS borrow_state, ub.BookingState AS booking_state "
    "FROM user_book ub LEFT JOIN book b ON b.BookId = ub.BookId"
)


def _clean(value):
    return "" if value is None else str(value).strip()


def _today_str():
    return date.today().isoformat()


def _annotate(record):
    """Add due_date and overdue flags to an active loan record."""
    record["due_date"] = None
    record["overdue"] = False
    if record.get("borrow_state") == 1 and record.get("borrow_time"):
        try:
            due = date.fromisoformat(record["borrow_time"]) + timedelta(days=LOAN_PERIOD_DAYS)
        except ValueError:
            return record
        record["due_date"] = due.isoformat()
        record["overdue"] = date.today() > due
    return record


def _actor_may_act_for(student_id):
    """Borrowing requires a logged-in session. Regular users may only act for their own account;
    administrators may act for anyone."""
    user = auth_service.current_user
    if user is None:
        return False, "Authentication required: please log in before borrowing books."
    if user.is_admin == 1:
        return True, ""
    if user.student_id != student_id:
        return False, "You can only borrow books for your own account."
    return True, ""


class BorrowService:
    """Business rules for loans, returns and reservation queues."""

    def __init__(self):
        self._db = db_manager

    # ----- helpers that run inside a transaction -------------------------
    @staticmethod
    def _fetch_book(conn, book_id):
        row = conn.execute("SELECT * FROM book WHERE BookId = ?", (book_id,)).fetchone()
        return dict(row) if row is not None else None

    @staticmethod
    def _count_active(conn, student_id):
        return conn.execute(
            "SELECT COUNT(*) FROM user_book WHERE StudentId = ? AND BorrowState = 1",
            (student_id,),
        ).fetchone()[0]

    @staticmethod
    def _has_active_loan(conn, student_id, book_id):
        return conn.execute(
            "SELECT COUNT(*) FROM user_book WHERE StudentId = ? AND BookId = ? AND BorrowState = 1",
            (student_id, book_id),
        ).fetchone()[0] > 0

    @staticmethod
    def _renumber_queue(conn, book_id):
        rows = conn.execute(
            "SELECT rowid AS rid FROM user_book WHERE BookId = ? AND BookingState > 0 "
            "ORDER BY BookingState, rowid",
            (book_id,),
        ).fetchall()
        for position, row in enumerate(rows, start=1):
            conn.execute("UPDATE user_book SET BookingState = ? WHERE rowid = ?",
                         (position, row["rid"]))

    def _process_reservation_queue(self, conn, book_id, title):
        """Assign a returned copy to the first user in the queue. Returns a notice string."""
        head = conn.execute(
            "SELECT rowid AS rid, StudentId FROM user_book WHERE BookId = ? AND BookingState > 0 "
            "AND BorrowState = 0 ORDER BY BookingState, rowid LIMIT 1",
            (book_id,),
        ).fetchone()
        if head is None:
            return ""
        student_id = head["StudentId"]
        if self._count_active(conn, student_id) >= MAX_BORROW_LIMIT:
            return (f" Notice: the next user in the queue ({student_id}) has reached the borrow limit; "
                    f"the copy stays in stock.")
        today = _today_str()
        conn.execute(
            "UPDATE user_book SET BorrowState = 1, BookingState = 0, BorrowTime = ?, ReturnTime = NULL, "
            "UpdateTime = CURRENT_TIMESTAMP WHERE rowid = ?",
            (today, head["rid"]),
        )
        conn.execute(
            "UPDATE book SET NumCanBorrow = NumCanBorrow - 1, NumBookinged = NumBookinged - 1, "
            "UpdateTime = CURRENT_TIMESTAMP WHERE BookId = ?",
            (book_id,),
        )
        self._renumber_queue(conn, book_id)
        log_operation("RESERVATION_FULFILLED", student_id, f"book={book_id}")
        return (f" Notice: the reserved copy of '{title}' has been assigned to student {student_id} "
                f"(queue position 1 fulfilled).")

    # ----- public operations ---------------------------------------------
    @guarded(db_failure)
    def borrow_book(self, student_id, book_id):
        sid = _clean(student_id)
        bid = _clean(book_id)
        if not sid or not bid:
            return False, "Student ID and Book ID are required."
        allowed, reason = _actor_may_act_for(sid)
        if not allowed:
            return False, reason
        if user_service.get_user_by_id(sid) is None:
            return False, f"User '{sid}' does not exist."
        with self._db.transaction() as conn:
            book = self._fetch_book(conn, bid)
            if book is None:
                return False, f"Book '{bid}' does not exist."
            title = book["BookName"]
            if self._count_active(conn, sid) >= MAX_BORROW_LIMIT:
                return False, (f"Borrow limit reached: at most {MAX_BORROW_LIMIT} books can be on loan "
                               f"at once. Please return a book first.")
            if self._has_active_loan(conn, sid, bid):
                return False, f"You already have '{title}' on loan."
            own = conn.execute(
                "SELECT rowid AS rid, BookingState FROM user_book WHERE StudentId = ? AND BookId = ? "
                "AND BookingState > 0",
                (sid, bid),
            ).fetchone()
            queued = conn.execute(
                "SELECT COUNT(*) FROM user_book WHERE BookId = ? AND BookingState > 0", (bid,)
            ).fetchone()[0]
            if book["NumCanBorrow"] <= 0:
                return False, (f"Insufficient stock: no copies of '{title}' are available. "
                               f"Use the reserve function to join the queue.")
            if own is None and queued > 0:
                return False, (f"Available copies of '{title}' are held for {queued} user(s) in the "
                               f"reservation queue. Please reserve the book instead.")
            if own is not None and own["BookingState"] > 1:
                return False, (f"Several users are ahead of you in the queue for '{title}' "
                               f"(your queue number: {own['BookingState']}).")
            today = _today_str()
            if own is not None:
                conn.execute(
                    "UPDATE user_book SET BorrowState = 1, BookingState = 0, BorrowTime = ?, "
                    "ReturnTime = NULL, UpdateTime = CURRENT_TIMESTAMP WHERE rowid = ?",
                    (today, own["rid"]),
                )
                conn.execute(
                    "UPDATE book SET NumBookinged = NumBookinged - 1, UpdateTime = CURRENT_TIMESTAMP "
                    "WHERE BookId = ?",
                    (bid,),
                )
                self._renumber_queue(conn, bid)
            else:
                conn.execute(
                    "INSERT INTO user_book (StudentId, BookId, BorrowTime, ReturnTime, BorrowState, BookingState) "
                    "VALUES (?, ?, ?, NULL, 1, 0)",
                    (sid, bid, today),
                )
            conn.execute(
                "UPDATE book SET NumCanBorrow = NumCanBorrow - 1, UpdateTime = CURRENT_TIMESTAMP "
                "WHERE BookId = ?",
                (bid,),
            )
        due = (date.fromisoformat(today) + timedelta(days=LOAN_PERIOD_DAYS)).isoformat()
        log_operation("BORROW", sid, f"book={bid}")
        return True, (f"Borrowing successful: '{title}' (Book ID: {bid}). "
                      f"Borrow date: {today}. Due date: {due}.")

    @guarded(db_failure)
    def return_book(self, student_id, book_id):
        sid = _clean(student_id)
        bid = _clean(book_id)
        if not sid or not bid:
            return False, "Student ID and Book ID are required."
        with self._db.transaction() as conn:
            book = self._fetch_book(conn, bid)
            if book is None:
                return False, f"Book '{bid}' does not exist."
            title = book["BookName"]
            loan = conn.execute(
                "SELECT rowid AS rid, BorrowTime FROM user_book WHERE StudentId = ? AND BookId = ? "
                "AND BorrowState = 1 ORDER BY BorrowTime, rowid LIMIT 1",
                (sid, bid),
            ).fetchone()
            if loan is None:
                return False, "No active loan of this book was found for that student ID."
            today = _today_str()
            conn.execute(
                "UPDATE user_book SET BorrowState = 0, ReturnTime = ?, UpdateTime = CURRENT_TIMESTAMP "
                "WHERE rowid = ?",
                (today, loan["rid"]),
            )
            conn.execute(
                "UPDATE book SET NumCanBorrow = MIN(NumStorage, NumCanBorrow + 1), "
                "UpdateTime = CURRENT_TIMESTAMP WHERE BookId = ?",
                (bid,),
            )
            notice = self._process_reservation_queue(conn, bid, title)
            borrowed_on = loan["BorrowTime"]
        days = (date.fromisoformat(today) - date.fromisoformat(borrowed_on)).days
        message = f"Return successful: '{title}' (Book ID: {bid}) returned on {today}."
        if days > LOAN_PERIOD_DAYS:
            message += (f" Note: the book was returned {days - LOAN_PERIOD_DAYS} day(s) "
                        f"after the due date (overdue).")
        message += notice
        log_operation("RETURN", sid, f"book={bid}")
        return True, message

    @guarded(db_failure)
    def reserve_book(self, student_id, book_id):
        sid = _clean(student_id)
        bid = _clean(book_id)
        if not sid or not bid:
            return False, "Student ID and Book ID are required."
        if user_service.get_user_by_id(sid) is None:
            return False, f"User '{sid}' does not exist."
        with self._db.transaction() as conn:
            book = self._fetch_book(conn, bid)
            if book is None:
                return False, f"Book '{bid}' does not exist."
            title = book["BookName"]
            if book["NumCanBorrow"] > 0:
                return False, f"'{title}' is currently available. Please borrow it instead of reserving."
            if self._has_active_loan(conn, sid, bid):
                return False, f"You already have '{title}' on loan."
            existing = conn.execute(
                "SELECT BookingState FROM user_book WHERE StudentId = ? AND BookId = ? AND BookingState > 0",
                (sid, bid),
            ).fetchone()
            if existing is not None:
                return False, (f"You are already in the reservation queue for '{title}' "
                               f"(queue number {existing['BookingState']}).")
            if book["NumBookinged"] >= book["NumStorage"]:
                return False, (f"The reservation queue for '{title}' is full "
                               f"(maximum reservations equal the stock quantity).")
            position = book["NumBookinged"] + 1
            conn.execute(
                "INSERT INTO user_book (StudentId, BookId, BorrowTime, ReturnTime, BorrowState, BookingState) "
                "VALUES (?, ?, ?, NULL, 0, ?)",
                (sid, bid, _today_str(), position),
            )
            conn.execute(
                "UPDATE book SET NumBookinged = NumBookinged + 1, UpdateTime = CURRENT_TIMESTAMP "
                "WHERE BookId = ?",
                (bid,),
            )
        log_operation("RESERVE", sid, f"book={bid}, queue={position}")
        return True, f"Reservation successful for '{title}'. Your queue number is {position}."

    @guarded(list)
    def _query(self, where, params=(), order="ub.BorrowTime, ub.rowid"):
        sql = f"{_CIRC_SELECT} WHERE {where} ORDER BY {order}"
        return [_annotate(row) for row in self._db.execute_query(sql, tuple(params))]

    def get_active_loans(self, student_id=None):
        if student_id:
            return self._query("ub.BorrowState = 1 AND ub.StudentId = ?", (_clean(student_id),))
        return self._query("ub.BorrowState = 1")

    def get_reservations(self, student_id=None):
        if student_id:
            return self._query("ub.BookingState > 0 AND ub.StudentId = ?", (_clean(student_id),),
                               order="ub.BookId, ub.BookingState")
        return self._query("ub.BookingState > 0", order="ub.BookId, ub.BookingState")

    def get_history(self, student_id):
        return self._query(
            "ub.BorrowState = 0 AND ub.BookingState = 0 AND ub.ReturnTime IS NOT NULL AND ub.StudentId = ?",
            (_clean(student_id),),
            order="ub.ReturnTime DESC, ub.rowid DESC",
        )

    def get_overdue_loans(self):
        return [loan for loan in self.get_active_loans() if loan.get("overdue")]

    @guarded(lambda: None)
    def get_book_status(self, book_id):
        """Return book details with its loans and reservation queue, or None."""
        book = book_service.get_book_by_id(book_id)
        if book is None:
            return None
        return {
            "book": book,
            "active_loans": self._query("ub.BorrowState = 1 AND ub.BookId = ?", (book.book_id,)),
            "reservations": self._query("ub.BookingState > 0 AND ub.BookId = ?", (book.book_id,),
                                        order="ub.BookingState"),
            "times_borrowed": self._db.execute_scalar(
                "SELECT COUNT(*) FROM user_book WHERE BookId = ? AND (BorrowState = 1 OR ReturnTime IS NOT NULL)",
                (book.book_id,),
            ),
        }


borrow_service = BorrowService()
