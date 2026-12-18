"""Circulation service: borrowing, returning, reservation queue and loan history."""
import datetime

from config.settings import LOAN_PERIOD_DAYS, MAX_BORROW_LIMIT
from services.auth_service import auth_service
from utils.database import BusinessRuleError, DatabaseError, db_manager, reindex_reservation_queue
from utils.logger import log_error, log_operation
from utils.validators import clean_text, validator


def today_str():
    return datetime.date.today().isoformat()


def due_date_for(borrow_time):
    try:
        start = datetime.date.fromisoformat(str(borrow_time)[:10])
    except (TypeError, ValueError):
        return None
    return (start + datetime.timedelta(days=LOAN_PERIOD_DAYS)).isoformat()


def is_overdue(borrow_time):
    due = due_date_for(borrow_time)
    if due is None:
        return False
    return today_str() > due


def _prepare(student_id, book_id):
    sid = clean_text(student_id)
    bid = clean_text(book_id)
    ok, message = validator.validate_student_id(sid)
    if not ok:
        return None, None, message
    ok, message = validator.validate_book_id(bid)
    if not ok:
        return None, None, message
    return sid, bid, None


def _active_loans(conn, student_id):
    return conn.execute(
        "SELECT COUNT(*) AS c FROM user_book WHERE StudentId = ? AND BorrowState = 1", (student_id,)
    ).fetchone()["c"]


def _active_loans_for_book(conn, book_id):
    return conn.execute(
        "SELECT COUNT(*) AS c FROM user_book WHERE BookId = ? AND BorrowState = 1", (book_id,)
    ).fetchone()["c"]


def _annotate(rows):
    for row in rows:
        active = bool(row["borrow_state"])
        row["due_date"] = due_date_for(row["borrow_time"]) if active else None
        row["overdue"] = active and is_overdue(row["borrow_time"])
    return rows


class BorrowService:
    def borrow_book(self, student_id, book_id):
        current = auth_service.current_user
        if current is None:
            return False, "You must log in before borrowing books."
        sid, bid, error = _prepare(student_id, book_id)
        if error:
            return False, error
        if not current.is_admin and current.student_id != sid:
            return False, "You can only borrow books for your own account."
        try:
            with db_manager.transaction() as conn:
                if conn.execute("SELECT StudentId FROM user WHERE StudentId = ?", (sid,)).fetchone() is None:
                    raise BusinessRuleError("User not found. Please check the student ID.")
                book = conn.execute("SELECT BookName, NumCanBorrow FROM book WHERE BookId = ?", (bid,)).fetchone()
                if book is None:
                    raise BusinessRuleError("Book not found. Please check the book ID.")
                duplicate = conn.execute(
                    "SELECT RecordId FROM user_book WHERE StudentId = ? AND BookId = ? AND BorrowState = 1",
                    (sid, bid),
                ).fetchone()
                if duplicate is not None:
                    raise BusinessRuleError("You already borrowed this book and have not returned it yet.")
                if _active_loans(conn, sid) >= MAX_BORROW_LIMIT:
                    raise BusinessRuleError(
                        f"Borrowing limit reached: you may hold at most {MAX_BORROW_LIMIT} books. Return a book first."
                    )
                if book["NumCanBorrow"] <= 0:
                    raise BusinessRuleError(
                        "Insufficient stock: no copies are available right now. You can place a reservation instead."
                    )
                conn.execute(
                    "UPDATE book SET NumStorage = NumStorage - 1, NumCanBorrow = NumCanBorrow - 1, "
                    "UpdateTime = CURRENT_TIMESTAMP WHERE BookId = ?",
                    (bid,),
                )
                reservation = conn.execute(
                    "SELECT RecordId FROM user_book WHERE StudentId = ? AND BookId = ? "
                    "AND BorrowState = 0 AND BookingState > 0",
                    (sid, bid),
                ).fetchone()
                if reservation is not None:
                    conn.execute("DELETE FROM user_book WHERE RecordId = ?", (reservation["RecordId"],))
                    conn.execute(
                        "UPDATE book SET NumBookinged = CASE WHEN NumBookinged > 0 THEN NumBookinged - 1 ELSE 0 END "
                        "WHERE BookId = ?",
                        (bid,),
                    )
                    reindex_reservation_queue(conn, bid)
                conn.execute(
                    "INSERT INTO user_book (StudentId, BookId, BorrowTime, BorrowState, BookingState) "
                    "VALUES (?, ?, ?, 1, 0)",
                    (sid, bid, today_str()),
                )
                title = book["BookName"]
        except BusinessRuleError as exc:
            return False, str(exc)
        except DatabaseError:
            return False, "Borrowing failed because of a database error. Please try again."
        log_operation("BORROW", sid, f"book={bid}")
        return True, (
            f"Borrow successful: '{title}' ({bid}). Borrow date {today_str()}, "
            f"due date {due_date_for(today_str())}."
        )

    def return_book(self, student_id, book_id):
        sid, bid, error = _prepare(student_id, book_id)
        if error:
            return False, error
        notice = None
        try:
            with db_manager.transaction() as conn:
                loan = conn.execute(
                    "SELECT RecordId FROM user_book WHERE StudentId = ? AND BookId = ? AND BorrowState = 1",
                    (sid, bid),
                ).fetchone()
                if loan is None:
                    raise BusinessRuleError("No active loan of this book was found under your account.")
                today = today_str()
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
                notice = self._assign_to_next_reserver(conn, bid)
        except BusinessRuleError as exc:
            return False, str(exc)
        except DatabaseError:
            return False, "Return failed because of a database error. Please try again."
        log_operation("RETURN", sid, f"book={bid}")
        message = f"Return successful. Return time: {today_str()}."
        if notice:
            message += " " + notice
        return True, message

    def _assign_to_next_reserver(self, conn, book_id):
        """Give a newly returned copy to the first reservation in the queue, if possible."""
        nxt = conn.execute(
            "SELECT RecordId, StudentId FROM user_book WHERE BookId = ? AND BorrowState = 0 AND BookingState > 0 "
            "ORDER BY BookingState, RecordId LIMIT 1",
            (book_id,),
        ).fetchone()
        if nxt is None:
            return None
        reserver = nxt["StudentId"]
        if _active_loans(conn, reserver) >= MAX_BORROW_LIMIT:
            return (
                f"Student {reserver} is first in the reservation queue but has reached the borrowing limit; "
                "the copy stays available."
            )
        conn.execute("DELETE FROM user_book WHERE RecordId = ?", (nxt["RecordId"],))
        conn.execute(
            "UPDATE book SET NumStorage = NumStorage - 1, NumCanBorrow = NumCanBorrow - 1, "
            "NumBookinged = CASE WHEN NumBookinged > 0 THEN NumBookinged - 1 ELSE 0 END, "
            "UpdateTime = CURRENT_TIMESTAMP WHERE BookId = ?",
            (book_id,),
        )
        reindex_reservation_queue(conn, book_id)
        conn.execute(
            "INSERT INTO user_book (StudentId, BookId, BorrowTime, BorrowState, BookingState) VALUES (?, ?, ?, 1, 0)",
            (reserver, book_id, today_str()),
        )
        log_operation("RESERVATION_FULFILLED", reserver, f"book={book_id}")
        return f"Notice: a returned copy was assigned to student {reserver} from the reservation queue."

    def reserve_book(self, student_id, book_id):
        sid, bid, error = _prepare(student_id, book_id)
        if error:
            return False, error
        try:
            with db_manager.transaction() as conn:
                if conn.execute("SELECT StudentId FROM user WHERE StudentId = ?", (sid,)).fetchone() is None:
                    raise BusinessRuleError("User not found. Please check the student ID.")
                book = conn.execute(
                    "SELECT BookName, NumStorage, NumCanBorrow, NumBookinged FROM book WHERE BookId = ?", (bid,)
                ).fetchone()
                if book is None:
                    raise BusinessRuleError("Book not found. Please check the book ID.")
                if book["NumCanBorrow"] > 0:
                    raise BusinessRuleError("Copies are available now. Please borrow the book directly instead.")
                if conn.execute(
                    "SELECT RecordId FROM user_book WHERE StudentId = ? AND BookId = ? AND BorrowState = 1",
                    (sid, bid),
                ).fetchone() is not None:
                    raise BusinessRuleError("You already have this book on loan.")
                existing = conn.execute(
                    "SELECT BookingState FROM user_book WHERE StudentId = ? AND BookId = ? "
                    "AND BorrowState = 0 AND BookingState > 0",
                    (sid, bid),
                ).fetchone()
                if existing is not None:
                    raise BusinessRuleError(
                        f"You already have a reservation for this book (queue number {existing['BookingState']})."
                    )
                capacity = book["NumStorage"] + _active_loans_for_book(conn, bid)
                if book["NumBookinged"] >= capacity:
                    raise BusinessRuleError("The reservation queue for this book is full.")
                position = conn.execute(
                    "SELECT COALESCE(MAX(BookingState), 0) + 1 AS p FROM user_book "
                    "WHERE BookId = ? AND BorrowState = 0 AND BookingState > 0",
                    (bid,),
                ).fetchone()["p"]
                conn.execute(
                    "INSERT INTO user_book (StudentId, BookId, BorrowTime, BorrowState, BookingState) "
                    "VALUES (?, ?, ?, 0, ?)",
                    (sid, bid, today_str(), position),
                )
                conn.execute(
                    "UPDATE book SET NumBookinged = NumBookinged + 1, UpdateTime = CURRENT_TIMESTAMP WHERE BookId = ?",
                    (bid,),
                )
                title = book["BookName"]
        except BusinessRuleError as exc:
            return False, str(exc)
        except DatabaseError:
            return False, "Reservation failed because of a database error. Please try again."
        log_operation("RESERVE", sid, f"book={bid} queue={position}")
        return True, f"Reservation successful for '{title}'. Your queue number is {position}."

    def cancel_reservation(self, student_id, book_id):
        sid, bid, error = _prepare(student_id, book_id)
        if error:
            return False, error
        try:
            with db_manager.transaction() as conn:
                reservation = conn.execute(
                    "SELECT RecordId FROM user_book WHERE StudentId = ? AND BookId = ? "
                    "AND BorrowState = 0 AND BookingState > 0",
                    (sid, bid),
                ).fetchone()
                if reservation is None:
                    raise BusinessRuleError("No reservation for this book was found under your account.")
                conn.execute("DELETE FROM user_book WHERE RecordId = ?", (reservation["RecordId"],))
                conn.execute(
                    "UPDATE book SET NumBookinged = CASE WHEN NumBookinged > 0 THEN NumBookinged - 1 ELSE 0 END "
                    "WHERE BookId = ?",
                    (bid,),
                )
                reindex_reservation_queue(conn, bid)
        except BusinessRuleError as exc:
            return False, str(exc)
        except DatabaseError:
            return False, "Cancellation failed because of a database error."
        log_operation("CANCEL_RESERVATION", sid, f"book={bid}")
        return True, "Reservation cancelled. The queue has been updated."

    def get_user_circulation(self, student_id):
        """Return {'current': [...], 'reservations': [...], 'history': [...]} for a user."""
        result = {"current": [], "reservations": [], "history": []}
        sid = clean_text(student_id)
        try:
            rows = db_manager.execute_query(
                "SELECT ub.RecordId AS record_id, ub.BookId AS book_id, b.BookName AS book_name, "
                "ub.BorrowTime AS borrow_time, ub.ReturnTime AS return_time, "
                "ub.BorrowState AS borrow_state, ub.BookingState AS queue_position, "
                "ub.CreateTime AS reserved_on "
                "FROM user_book ub JOIN book b ON b.BookId = ub.BookId "
                "WHERE ub.StudentId = ? ORDER BY ub.BorrowTime, ub.RecordId",
                (sid,),
            )
        except DatabaseError:
            return result
        for row in _annotate(rows):
            if row["borrow_state"]:
                result["current"].append(row)
            elif row["queue_position"] > 0:
                result["reservations"].append(row)
            else:
                result["history"].append(row)
        result["history"].sort(key=lambda r: r["return_time"] or "", reverse=True)
        return result

    def list_active_loans(self):
        try:
            rows = db_manager.execute_query(
                "SELECT ub.RecordId AS record_id, ub.StudentId AS student_id, u.Name AS student_name, "
                "ub.BookId AS book_id, b.BookName AS book_name, ub.BorrowTime AS borrow_time, "
                "ub.BorrowState AS borrow_state "
                "FROM user_book ub JOIN user u ON u.StudentId = ub.StudentId "
                "JOIN book b ON b.BookId = ub.BookId WHERE ub.BorrowState = 1 ORDER BY ub.BorrowTime"
            )
        except DatabaseError as exc:
            log_error("LIST_LOANS", str(exc))
            return []
        return _annotate(rows)


borrow_service = BorrowService()
