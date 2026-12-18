"""Circulation service: borrowing, returning, reserving and circulation queries."""

from datetime import date, datetime, timedelta

from config import settings
from models.circulation_record import CirculationRecord
from services.auth_service import auth_service
from utils.database import DatabaseError, db_manager
from utils.logger import log_error, log_operation
from utils.validators import validator


def _today_text():
    return date.today().strftime(settings.DATE_FORMAT)


def _due_text(borrow_text):
    borrowed = datetime.strptime(borrow_text, settings.DATE_FORMAT).date()
    return (borrowed + timedelta(days=settings.LOAN_PERIOD_DAYS)).strftime(settings.DATE_FORMAT)


def _fetch_one(conn, sql, params=()):
    row = conn.execute(sql, tuple(params)).fetchone()
    return dict(row) if row is not None else None


def _count(conn, sql, params=()):
    row = conn.execute(sql, tuple(params)).fetchone()
    return int(row[0]) if row is not None else 0


def _shift_queue(conn, book_id, removed_position):
    """Move everyone behind a removed reservation one place forward."""
    conn.execute(
        "UPDATE user_book SET BookingState = BookingState - 1, UpdateTime = CURRENT_TIMESTAMP "
        "WHERE BookId = ? AND BorrowState = 0 AND BookingState > ?",
        (book_id, removed_position),
    )


def _check_ids(student_id, book_id):
    ok, msg = validator.validate_student_id(student_id)
    if not ok:
        return False, msg
    return validator.validate_book_id(book_id)


_HISTORY_SQL = (
    "SELECT ur.*, b.BookName AS BookName FROM user_book ur "
    "JOIN book b ON b.BookId = ur.BookId WHERE ur.StudentId = ? AND {cond} "
    "ORDER BY ur.BorrowTime DESC, ur.RecordId DESC"
)
_BORROWED_COND = "ur.BorrowState = 1"
_RETURNED_COND = "ur.BorrowState = 0 AND ur.BookingState = 0 AND ur.ReturnTime IS NOT NULL"
_RESERVED_COND = "ur.BorrowState = 0 AND ur.BookingState > 0"


class BorrowService:
    """Business rules for loans and reservations. Each change runs in a transaction."""

    def borrow_book(self, student_id, book_id):
        if auth_service.current_user is None:
            return False, "Authentication required: please log in before borrowing books."
        ok, msg = _check_ids(student_id, book_id)
        if not ok:
            return False, msg
        sid = str(student_id).strip()
        bid = str(book_id).strip()
        try:
            with db_manager.transaction() as conn:
                if _fetch_one(conn, "SELECT StudentId FROM user WHERE StudentId = ?", (sid,)) is None:
                    return False, "Student ID not found."
                book = _fetch_one(conn, "SELECT * FROM book WHERE BookId = ?", (bid,))
                if book is None:
                    return False, "Book ID not found."
                if _count(conn, "SELECT COUNT(*) FROM user_book WHERE StudentId = ? AND BookId = ? "
                                "AND BorrowState = 1", (sid, bid)) > 0:
                    return False, "You already have this book on loan. Return it before borrowing again."
                if _count(conn, "SELECT COUNT(*) FROM user_book WHERE StudentId = ? AND BorrowState = 1",
                          (sid,)) >= settings.MAX_BORROW_LIMIT:
                    return False, (
                        f"Borrowing limit reached (limit: {settings.MAX_BORROW_LIMIT} books per user). "
                        "You have reached the borrowing limit; return a book first."
                    )
                own = _fetch_one(
                    conn,
                    "SELECT RecordId, BookingState FROM user_book WHERE StudentId = ? AND BookId = ? "
                    "AND BorrowState = 0 AND BookingState > 0",
                    (sid, bid),
                )
                reserved_by_others = book["NumBookinged"] - (1 if own else 0)
                free = book["NumCanBorrow"] - reserved_by_others
                if free <= 0:
                    if book["NumCanBorrow"] <= 0:
                        return False, (
                            "Insufficient stock: no copies are available (insufficient inventory). "
                            "You may reserve this book instead."
                        )
                    return False, (
                        "All available copies are held for the reservation queue. Please reserve this book instead."
                    )

                if own:
                    conn.execute("DELETE FROM user_book WHERE RecordId = ?", (own["RecordId"],))
                    _shift_queue(conn, bid, own["BookingState"])
                    conn.execute(
                        "UPDATE book SET NumBookinged = NumBookinged - 1, UpdateTime = CURRENT_TIMESTAMP "
                        "WHERE BookId = ?",
                        (bid,),
                    )

                borrow_date = _today_text()
                conn.execute(
                    "INSERT INTO user_book (StudentId, BookId, BorrowTime, ReturnTime, BorrowState, BookingState) "
                    "VALUES (?, ?, ?, NULL, 1, 0)",
                    (sid, bid, borrow_date),
                )
                conn.execute(
                    "UPDATE book SET NumCanBorrow = NumCanBorrow - 1, UpdateTime = CURRENT_TIMESTAMP "
                    "WHERE BookId = ?",
                    (bid,),
                )
                remaining = book["NumCanBorrow"] - 1
                title = book["BookName"]
                due = _due_text(borrow_date)
        except DatabaseError as exc:
            return False, str(exc)
        log_operation("borrow", sid, f"borrowed {bid} '{title}', due {due}")
        return True, (
            f"Borrow successful: '{title}' (ID: {bid}). Borrowed on {borrow_date}, due {due}. "
            f"Copies still available: {remaining}."
        )

    def return_book(self, student_id, book_id):
        ok, msg = _check_ids(student_id, book_id)
        if not ok:
            return False, msg
        sid = str(student_id).strip()
        bid = str(book_id).strip()
        try:
            with db_manager.transaction() as conn:
                loan = _fetch_one(
                    conn,
                    "SELECT * FROM user_book WHERE StudentId = ? AND BookId = ? AND BorrowState = 1 "
                    "ORDER BY RecordId DESC LIMIT 1",
                    (sid, bid),
                )
                if loan is None:
                    return False, "No active loan of this book was found for this student ID."
                return_date = _today_text()
                if return_date < loan["BorrowTime"]:
                    return False, "Return time must be later than the borrow time."
                conn.execute(
                    "UPDATE user_book SET BorrowState = 0, ReturnTime = ?, UpdateTime = CURRENT_TIMESTAMP "
                    "WHERE RecordId = ?",
                    (return_date, loan["RecordId"]),
                )
                conn.execute(
                    "UPDATE book SET NumCanBorrow = NumCanBorrow + 1, UpdateTime = CURRENT_TIMESTAMP "
                    "WHERE BookId = ?",
                    (bid,),
                )
                book = _fetch_one(conn, "SELECT BookName, NumCanBorrow FROM book WHERE BookId = ?", (bid,))
                queue_length = _count(
                    conn,
                    "SELECT COUNT(*) FROM user_book WHERE BookId = ? AND BorrowState = 0 AND BookingState > 0",
                    (bid,),
                )
                next_in_line = _fetch_one(
                    conn,
                    "SELECT StudentId, BookingState FROM user_book WHERE BookId = ? "
                    "AND BorrowState = 0 AND BookingState > 0 ORDER BY BookingState LIMIT 1",
                    (bid,),
                )
                borrowed = datetime.strptime(loan["BorrowTime"], settings.DATE_FORMAT).date()
                days_held = (date.today() - borrowed).days
        except DatabaseError as exc:
            return False, str(exc)

        title = book["BookName"] if book else bid
        log_operation("return", sid, f"returned {bid} '{title}'")
        message = f"Return successful: '{title}' (ID: {bid}) returned on {return_date}."
        if days_held > settings.LOAN_PERIOD_DAYS:
            message += f" The book was {days_held - settings.LOAN_PERIOD_DAYS} day(s) overdue."
        if next_in_line is not None:
            log_operation(
                "reservation_notify",
                next_in_line["StudentId"],
                f"book {bid} is available; you are first in the reservation queue",
            )
            message += f" {queue_length} reservation(s) are waiting; the first in line has been notified."
        message += f" Copies now available: {book['NumCanBorrow'] if book else 'unknown'}."
        return True, message

    def reserve_book(self, student_id, book_id):
        ok, msg = _check_ids(student_id, book_id)
        if not ok:
            return False, msg
        sid = str(student_id).strip()
        bid = str(book_id).strip()
        try:
            with db_manager.transaction() as conn:
                if _fetch_one(conn, "SELECT StudentId FROM user WHERE StudentId = ?", (sid,)) is None:
                    return False, "Student ID not found."
                book = _fetch_one(conn, "SELECT * FROM book WHERE BookId = ?", (bid,))
                if book is None:
                    return False, "Book ID not found."
                existing = _fetch_one(
                    conn,
                    "SELECT BookingState FROM user_book WHERE StudentId = ? AND BookId = ? "
                    "AND BorrowState = 0 AND BookingState > 0",
                    (sid, bid),
                )
                if existing is not None:
                    return False, (
                        "You are already in the reservation queue for this book "
                        f"(queue number {existing['BookingState']})."
                    )
                if book["NumCanBorrow"] - book["NumBookinged"] > 0:
                    return False, "Copies are currently available. Please borrow the book instead of reserving it."
                if book["NumBookinged"] >= book["NumStorage"]:
                    return False, "The reservation queue is full (reservations cannot exceed the stock quantity)."
                position = book["NumBookinged"] + 1
                conn.execute(
                    "INSERT INTO user_book (StudentId, BookId, BorrowTime, ReturnTime, BorrowState, BookingState) "
                    "VALUES (?, ?, ?, NULL, 0, ?)",
                    (sid, bid, _today_text(), position),
                )
                conn.execute(
                    "UPDATE book SET NumBookinged = NumBookinged + 1, UpdateTime = CURRENT_TIMESTAMP "
                    "WHERE BookId = ?",
                    (bid,),
                )
                title = book["BookName"]
        except DatabaseError as exc:
            return False, str(exc)
        log_operation("reserve", sid, f"reserved {bid} '{title}' at queue {position}")
        return True, f"Reservation successful for '{title}' (ID: {bid}). Your queue number is {position}."

    def cancel_reservation(self, student_id, book_id):
        ok, msg = _check_ids(student_id, book_id)
        if not ok:
            return False, msg
        sid = str(student_id).strip()
        bid = str(book_id).strip()
        try:
            with db_manager.transaction() as conn:
                existing = _fetch_one(
                    conn,
                    "SELECT RecordId, BookingState FROM user_book WHERE StudentId = ? AND BookId = ? "
                    "AND BorrowState = 0 AND BookingState > 0",
                    (sid, bid),
                )
                if existing is None:
                    return False, "You have no pending reservation for this book."
                conn.execute("DELETE FROM user_book WHERE RecordId = ?", (existing["RecordId"],))
                _shift_queue(conn, bid, existing["BookingState"])
                conn.execute(
                    "UPDATE book SET NumBookinged = NumBookinged - 1, UpdateTime = CURRENT_TIMESTAMP "
                    "WHERE BookId = ?",
                    (bid,),
                )
        except DatabaseError as exc:
            return False, str(exc)
        log_operation("reserve_cancel", sid, f"cancelled reservation for {bid}")
        return True, "Reservation cancelled. The queue has been updated."

    def get_user_history(self, student_id):
        """Return {'borrowed': [...], 'returned': [...], 'reservations': [...]}."""
        result = {"borrowed": [], "returned": [], "reservations": []}
        sid = "" if student_id is None else str(student_id).strip()
        conditions = {"borrowed": _BORROWED_COND, "returned": _RETURNED_COND, "reservations": _RESERVED_COND}
        try:
            for key, cond in conditions.items():
                rows = db_manager.execute_query(_HISTORY_SQL.format(cond=cond), (sid,))
                result[key] = [CirculationRecord.from_row(row) for row in rows]
        except DatabaseError as exc:
            log_error("history", str(exc))
        return result

    def get_active_loan_count(self, student_id):
        rows = db_manager.execute_query(
            "SELECT COUNT(*) AS cnt FROM user_book WHERE StudentId = ? AND BorrowState = 1",
            (str(student_id).strip(),),
        )
        return int(rows[0]["cnt"])

    def list_active_loans(self):
        rows = db_manager.execute_query(
            "SELECT ur.*, b.BookName AS BookName, u.Name AS UserName FROM user_book ur "
            "JOIN book b ON b.BookId = ur.BookId JOIN user u ON u.StudentId = ur.StudentId "
            "WHERE ur.BorrowState = 1 ORDER BY ur.BorrowTime, ur.RecordId"
        )
        return [CirculationRecord.from_row(row) for row in rows]

    def list_reservations(self):
        rows = db_manager.execute_query(
            "SELECT ur.*, b.BookName AS BookName, u.Name AS UserName FROM user_book ur "
            "JOIN book b ON b.BookId = ur.BookId JOIN user u ON u.StudentId = ur.StudentId "
            "WHERE ur.BorrowState = 0 AND ur.BookingState > 0 ORDER BY ur.BookId, ur.BookingState"
        )
        return [CirculationRecord.from_row(row) for row in rows]

    def list_overdue_loans(self):
        cutoff = (date.today() - timedelta(days=settings.LOAN_PERIOD_DAYS)).strftime(settings.DATE_FORMAT)
        rows = db_manager.execute_query(
            "SELECT ur.*, b.BookName AS BookName, u.Name AS UserName FROM user_book ur "
            "JOIN book b ON b.BookId = ur.BookId JOIN user u ON u.StudentId = ur.StudentId "
            "WHERE ur.BorrowState = 1 AND ur.BorrowTime < ? ORDER BY ur.BorrowTime",
            (cutoff,),
        )
        return [CirculationRecord.from_row(row) for row in rows]


borrow_service = BorrowService()
