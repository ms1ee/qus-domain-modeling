"""Circulation service: borrowing, returning and the reservation queue."""
from datetime import date, timedelta

from config.settings import LOAN_PERIOD_DAYS, MAX_BORROW_LIMIT
from services.auth_service import auth_service
from utils.database import BusinessRuleError, DatabaseError, db_manager
from utils.logger import log_operation
from utils.validators import clean


def _fetch_book(conn, book_id):
    row = conn.execute("SELECT * FROM book WHERE BookId = ?", (book_id,)).fetchone()
    return dict(row) if row else None


def _user_exists(conn, student_id):
    return conn.execute("SELECT 1 FROM user WHERE StudentId = ?", (student_id,)).fetchone() is not None


def _count(conn, sql, params):
    return conn.execute(sql, params).fetchone()["total"]


def _due_date(borrow_time):
    return date.fromisoformat(borrow_time) + timedelta(days=LOAN_PERIOD_DAYS)


def _safe_due(borrow_time):
    try:
        return _due_date(borrow_time).isoformat()
    except (TypeError, ValueError):
        return "-"


def _is_overdue(borrow_time):
    try:
        return date.today() > _due_date(borrow_time)
    except (TypeError, ValueError):
        return False


def _check_session(student_id):
    """Authentication check: a login is required and regular users act only for themselves."""
    user = auth_service.current_user
    if user is None:
        return False, "Please log in before performing circulation operations."
    if not user.is_admin and user.student_id != student_id:
        return False, "You can only perform circulation operations on your own account."
    return True, ""


class BorrowService:
    def borrow_book(self, student_id, book_id):
        """Borrow one copy of a book. Returns (success, message).

        Rule order: user/book existence, borrowing limit, duplicate loan, then stock.
        """
        sid = clean(student_id)
        bid = clean(book_id)
        if not sid or not bid:
            return False, "Student ID and Book ID are required."
        ok, message = _check_session(sid)
        if not ok:
            return False, message
        today = date.today().isoformat()
        try:
            with db_manager.transaction() as conn:
                if not _user_exists(conn, sid):
                    raise BusinessRuleError(f"Student '{sid}' does not exist.")
                book = _fetch_book(conn, bid)
                if book is None:
                    raise BusinessRuleError(f"Book '{bid}' does not exist.")
                title = book["BookName"]
                active = _count(conn,
                                "SELECT COUNT(*) AS total FROM user_book WHERE StudentId = ? AND BorrowState = 1",
                                (sid,))
                if active >= MAX_BORROW_LIMIT:
                    raise BusinessRuleError(
                        f"Borrowing limit reached: you already have {active} book(s) on loan "
                        f"(maximum {MAX_BORROW_LIMIT}). Return a book first."
                    )
                duplicate = _count(conn,
                                   "SELECT COUNT(*) AS total FROM user_book "
                                   "WHERE StudentId = ? AND BookId = ? AND BorrowState = 1",
                                   (sid, bid))
                if duplicate:
                    raise BusinessRuleError("You already borrowed this book and have not returned it yet.")
                if book["NumCanBorrow"] <= 0:
                    raise BusinessRuleError(
                        f"Insufficient stock: no copies of '{title}' are available. "
                        "You may reserve this book instead."
                    )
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
        except BusinessRuleError as exc:
            return False, str(exc)
        except DatabaseError:
            return False, "Borrowing failed because of a database error. Please try again."
        due = _safe_due(today)
        log_operation("BORROW_BOOK", sid, f"book={bid}")
        return True, f"Borrowed '{title}' successfully. Borrow date: {today}. Due date: {due}."

    def return_book(self, student_id, book_id):
        """Return a borrowed book and hand it to the next reservation, if any."""
        sid = clean(student_id)
        bid = clean(book_id)
        if not sid or not bid:
            return False, "Student ID and Book ID are required."
        ok, message = _check_session(sid)
        if not ok:
            return False, message
        today = date.today().isoformat()
        notice = ""
        try:
            with db_manager.transaction() as conn:
                book = _fetch_book(conn, bid)
                if book is None:
                    raise BusinessRuleError(f"Book '{bid}' does not exist.")
                loan = conn.execute(
                    "SELECT id FROM user_book WHERE StudentId = ? AND BookId = ? AND BorrowState = 1 "
                    "ORDER BY id LIMIT 1",
                    (sid, bid),
                ).fetchone()
                if loan is None:
                    raise BusinessRuleError("No active loan of this book was found for this student.")
                conn.execute(
                    "UPDATE user_book SET BorrowState = 0, ReturnTime = ?, UpdateTime = CURRENT_TIMESTAMP "
                    "WHERE id = ?",
                    (today, loan["id"]),
                )
                conn.execute(
                    "UPDATE book SET NumCanBorrow = MIN(NumCanBorrow + 1, NumStorage), "
                    "UpdateTime = CURRENT_TIMESTAMP WHERE BookId = ?",
                    (bid,),
                )
                next_reservation = conn.execute(
                    "SELECT id, StudentId, BookingState FROM user_book "
                    "WHERE BookId = ? AND BookingState > 0 ORDER BY BookingState, id LIMIT 1",
                    (bid,),
                ).fetchone()
                if next_reservation is not None:
                    conn.execute(
                        "UPDATE user_book SET BookingState = 0, UpdateTime = CURRENT_TIMESTAMP WHERE id = ?",
                        (next_reservation["id"],),
                    )
                    conn.execute(
                        "UPDATE book SET NumBookinged = MAX(NumBookinged - 1, 0) WHERE BookId = ?",
                        (bid,),
                    )
                    notice = (f"\n  Reservation notice: student {next_reservation['StudentId']} "
                              f"(queue #{next_reservation['BookingState']}) may now borrow this book.")
                title = book["BookName"]
        except BusinessRuleError as exc:
            return False, str(exc)
        except DatabaseError:
            return False, "Return failed because of a database error. Please try again."
        log_operation("RETURN_BOOK", sid, f"book={bid}")
        return True, f"Book '{title}' returned successfully on {today}.{notice}"

    def reserve_book(self, student_id, book_id):
        """Join the reservation queue for a book with no available copies."""
        sid = clean(student_id)
        bid = clean(book_id)
        if not sid or not bid:
            return False, "Student ID and Book ID are required."
        ok, message = _check_session(sid)
        if not ok:
            return False, message
        today = date.today().isoformat()
        try:
            with db_manager.transaction() as conn:
                if not _user_exists(conn, sid):
                    raise BusinessRuleError(f"Student '{sid}' does not exist.")
                book = _fetch_book(conn, bid)
                if book is None:
                    raise BusinessRuleError(f"Book '{bid}' does not exist.")
                title = book["BookName"]
                if book["NumCanBorrow"] > 0:
                    raise BusinessRuleError(
                        f"'{title}' has copies available. Please borrow it instead of reserving."
                    )
                if book["NumBookinged"] >= book["NumStorage"]:
                    raise BusinessRuleError("The reservation queue for this book is full.")
                existing = conn.execute(
                    "SELECT BookingState FROM user_book WHERE StudentId = ? AND BookId = ? AND BookingState > 0",
                    (sid, bid),
                ).fetchone()
                if existing is not None:
                    raise BusinessRuleError(
                        f"You already hold reservation queue number {existing['BookingState']} for this book."
                    )
                borrowing = _count(conn,
                                   "SELECT COUNT(*) AS total FROM user_book "
                                   "WHERE StudentId = ? AND BookId = ? AND BorrowState = 1",
                                   (sid, bid))
                if borrowing:
                    raise BusinessRuleError("You are currently borrowing this book.")
                queue_no = _count(conn,
                                  "SELECT COALESCE(MAX(BookingState), 0) + 1 AS total FROM user_book "
                                  "WHERE BookId = ? AND BookingState > 0",
                                  (bid,))
                conn.execute(
                    "INSERT INTO user_book (StudentId, BookId, BorrowTime, ReturnTime, BorrowState, BookingState) "
                    "VALUES (?, ?, ?, NULL, 0, ?)",
                    (sid, bid, today, queue_no),
                )
                conn.execute(
                    "UPDATE book SET NumBookinged = NumBookinged + 1, UpdateTime = CURRENT_TIMESTAMP "
                    "WHERE BookId = ?",
                    (bid,),
                )
        except BusinessRuleError as exc:
            return False, str(exc)
        except DatabaseError:
            return False, "Reservation failed because of a database error. Please try again."
        log_operation("RESERVE_BOOK", sid, f"book={bid} queue={queue_no}")
        return True, f"Reservation successful for '{title}'. Your queue number: {queue_no}."

    def cancel_reservation(self, student_id, book_id):
        """Withdraw the student's place in the reservation queue."""
        sid = clean(student_id)
        bid = clean(book_id)
        ok, message = _check_session(sid)
        if not ok:
            return False, message
        try:
            with db_manager.transaction() as conn:
                row = conn.execute(
                    "SELECT id FROM user_book WHERE StudentId = ? AND BookId = ? AND BookingState > 0",
                    (sid, bid),
                ).fetchone()
                if row is None:
                    raise BusinessRuleError("No active reservation for this book was found.")
                conn.execute(
                    "UPDATE user_book SET BookingState = 0, UpdateTime = CURRENT_TIMESTAMP WHERE id = ?",
                    (row["id"],),
                )
                conn.execute(
                    "UPDATE book SET NumBookinged = MAX(NumBookinged - 1, 0) WHERE BookId = ?",
                    (bid,),
                )
        except BusinessRuleError as exc:
            return False, str(exc)
        except DatabaseError:
            return False, "Cancellation failed because of a database error."
        log_operation("CANCEL_RESERVATION", sid, f"book={bid}")
        return True, "Your reservation has been cancelled."

    def get_user_circulation(self, student_id):
        """Return borrowed, reserved and historical records for a student (or None on error)."""
        sid = clean(student_id)
        try:
            rows = db_manager.execute_query(
                "SELECT ub.BookId, ub.BorrowTime, ub.ReturnTime, ub.BorrowState, ub.BookingState, b.BookName "
                "FROM user_book ub JOIN book b ON b.BookId = ub.BookId "
                "WHERE ub.StudentId = ? ORDER BY ub.id DESC",
                (sid,),
            )
        except DatabaseError:
            return None
        borrowed, reserved, history = [], [], []
        for row in rows:
            item = {
                "book_id": row["BookId"],
                "book_name": row["BookName"],
                "borrow_time": row["BorrowTime"],
                "return_time": row["ReturnTime"] or "-",
                "queue": row["BookingState"] or "-",
                "due_date": "-",
            }
            if row["BorrowState"]:
                item["due_date"] = _safe_due(row["BorrowTime"])
                item["status"] = "OVERDUE" if _is_overdue(row["BorrowTime"]) else "BORROWED"
                borrowed.append(item)
            elif row["BookingState"] and row["BookingState"] > 0:
                item["status"] = "RESERVED"
                reserved.append(item)
            else:
                item["status"] = "RETURNED" if row["ReturnTime"] else "RESERVATION CLOSED"
                history.append(item)
        return {"borrowed": borrowed, "reservations": reserved, "history": history}

    def get_all_active_loans(self):
        """Return all current loans with student and book details."""
        try:
            rows = db_manager.execute_query(
                "SELECT ub.StudentId, u.Name, ub.BookId, b.BookName, ub.BorrowTime "
                "FROM user_book ub JOIN user u ON u.StudentId = ub.StudentId "
                "JOIN book b ON b.BookId = ub.BookId "
                "WHERE ub.BorrowState = 1 ORDER BY ub.BorrowTime, ub.id",
            )
        except DatabaseError:
            return []
        return [
            {
                "student_id": r["StudentId"],
                "student_name": r["Name"],
                "book_id": r["BookId"],
                "book_name": r["BookName"],
                "borrow_time": r["BorrowTime"],
                "due_date": _safe_due(r["BorrowTime"]),
                "status": "OVERDUE" if _is_overdue(r["BorrowTime"]) else "BORROWED",
            }
            for r in rows
        ]


borrow_service = BorrowService()
