"""Circulation service: borrowing, returning, reservations and loan queries."""
from datetime import date, datetime, timedelta

from config.settings import LOAN_PERIOD_DAYS, MAX_BORROW_LIMIT
from services.auth_service import auth_service
from utils.database import (
    BusinessRuleError,
    DatabaseError,
    db_manager,
    query_on,
    reorder_reservation_queue,
    update_on,
)
from utils.logger import log_error, log_operation
from utils.validators import validator


def _today_str():
    return date.today().isoformat()


def due_date_for(borrow_time):
    """Due date (date object) for a loan that started on borrow_time (YYYY-MM-DD)."""
    return datetime.strptime(str(borrow_time), "%Y-%m-%d").date() + timedelta(days=LOAN_PERIOD_DAYS)


def _clean(value):
    return "" if value is None else str(value).strip()


def _count_active_loans(conn, sid):
    return query_on(
        conn, "SELECT COUNT(*) AS c FROM user_book WHERE StudentId = ? AND BorrowState = 1", (sid,)
    )[0]["c"]


def _require_user(conn, sid):
    if not query_on(conn, "SELECT StudentId FROM user WHERE StudentId = ?", (sid,)):
        raise BusinessRuleError("User not found.")


def _require_book(conn, bid):
    rows = query_on(conn, "SELECT * FROM book WHERE BookId = ?", (bid,))
    if not rows:
        raise BusinessRuleError("Book not found.")
    return rows[0]


def _annotate_loan(row):
    """Add DueDate and Overdue fields to a loan row."""
    try:
        due = due_date_for(row["BorrowTime"])
        row["DueDate"] = due.isoformat()
        row["Overdue"] = date.today() > due
    except (ValueError, TypeError):
        row["DueDate"] = "unknown"
        row["Overdue"] = False
    return row


class BorrowService:
    def _normalize(self, student_id, book_id):
        sid = _clean(student_id)
        bid = _clean(book_id)
        ok, err = validator.validate_student_id(sid)
        if not ok:
            return None, None, err
        ok, err = validator.validate_book_id(bid)
        if not ok:
            return None, None, err
        return sid, bid, ""

    def borrow_book(self, student_id, book_id):
        """Borrow one copy. Returns (success, message)."""
        sid, bid, err = self._normalize(student_id, book_id)
        if err:
            return False, err
        current = auth_service.current_user
        if current is None:
            return False, "Please log in before borrowing books."
        if current["StudentId"] != sid and not auth_service.is_admin():
            return False, "You can only borrow books for your own account."
        try:
            with db_manager.transaction() as conn:
                _require_user(conn, sid)
                book = _require_book(conn, bid)
                if query_on(
                    conn,
                    "SELECT rowid AS rid FROM user_book WHERE StudentId = ? AND BookId = ? AND BorrowState = 1",
                    (sid, bid),
                ):
                    raise BusinessRuleError("You have already borrowed this book.")
                if _count_active_loans(conn, sid) >= MAX_BORROW_LIMIT:
                    raise BusinessRuleError(
                        f"Borrowing limit reached: you may hold at most {MAX_BORROW_LIMIT} books at a time."
                    )
                if book["NumCanBorrow"] <= 0:
                    raise BusinessRuleError(
                        f"Insufficient stock for '{book['BookName']}'. You may join the reservation queue."
                    )
                update_on(
                    conn,
                    "UPDATE book SET NumStorage = NumStorage - 1, NumCanBorrow = NumCanBorrow - 1, "
                    "UpdateTime = CURRENT_TIMESTAMP WHERE BookId = ?",
                    (bid,),
                )
                update_on(
                    conn,
                    "INSERT INTO user_book (StudentId, BookId, BorrowTime, BorrowState, BookingState) "
                    "VALUES (?, ?, ?, 1, 0)",
                    (sid, bid, _today_str()),
                )
        except BusinessRuleError as exc:
            return False, str(exc)
        except DatabaseError:
            return False, "Borrowing failed because of a database error. Please try again."
        due = due_date_for(_today_str())
        log_operation("borrow", sid, f"book={bid}")
        return True, (
            f"Borrow successful! '{book['BookName']}' borrowed on {_today_str()}. "
            f"Due date: {due.isoformat()}. Copies left: {book['NumCanBorrow'] - 1}."
        )

    def return_book(self, student_id, book_id):
        """Return one copy and process the reservation queue. Returns (success, message)."""
        sid, bid, err = self._normalize(student_id, book_id)
        if err:
            return False, err
        notice = None
        overdue_note = ""
        book_name = bid
        try:
            with db_manager.transaction() as conn:
                _require_user(conn, sid)
                book = _require_book(conn, bid)
                book_name = book["BookName"]
                loans = query_on(
                    conn,
                    "SELECT rowid AS rid, BorrowTime FROM user_book WHERE StudentId = ? AND BookId = ? "
                    "AND BorrowState = 1 ORDER BY rowid LIMIT 1",
                    (sid, bid),
                )
                if not loans:
                    raise BusinessRuleError("You have not borrowed this book.")
                today = _today_str()
                loan = _annotate_loan(loans[0])
                if loan["Overdue"]:
                    days = (date.today() - due_date_for(loan["BorrowTime"])).days
                    overdue_note = f" The book was returned {days} day(s) overdue."
                update_on(
                    conn,
                    "UPDATE user_book SET BorrowState = 0, ReturnTime = ?, UpdateTime = CURRENT_TIMESTAMP "
                    "WHERE rowid = ?",
                    (today, loan["rid"]),
                )
                update_on(
                    conn,
                    "UPDATE book SET NumStorage = NumStorage + 1, NumCanBorrow = NumCanBorrow + 1, "
                    "UpdateTime = CURRENT_TIMESTAMP WHERE BookId = ?",
                    (bid,),
                )
                notice = self._process_reservation_queue(conn, bid, book_name, today)
        except BusinessRuleError as exc:
            return False, str(exc)
        except DatabaseError:
            return False, "Return failed because of a database error. Please try again."
        log_operation("return", sid, f"book={bid}")
        message = f"Return successful! '{book_name}' returned on {_today_str()}.{overdue_note}"
        if notice:
            message += "\n" + notice
        return True, message

    def _process_reservation_queue(self, conn, bid, book_name, today):
        """Assign a returned copy to the first eligible reserved user. Returns a notice or None."""
        queue_rows = query_on(
            conn,
            "SELECT rowid AS rid, StudentId, BookingState FROM user_book WHERE BookId = ? "
            "AND BorrowState = 0 AND BookingState > 0 ORDER BY BookingState, rowid",
            (bid,),
        )
        notice = None
        for entry in queue_rows:
            if _count_active_loans(conn, entry["StudentId"]) >= MAX_BORROW_LIMIT:
                continue
            update_on(
                conn,
                "UPDATE user_book SET BorrowState = 1, BorrowTime = ?, ReturnTime = NULL, BookingState = 0, "
                "UpdateTime = CURRENT_TIMESTAMP WHERE rowid = ?",
                (today, entry["rid"]),
            )
            update_on(
                conn,
                "UPDATE book SET NumStorage = NumStorage - 1, NumCanBorrow = NumCanBorrow - 1, "
                "UpdateTime = CURRENT_TIMESTAMP WHERE BookId = ?",
                (bid,),
            )
            due = due_date_for(today).isoformat()
            notice = (
                f"Notification: '{book_name}' has been assigned to reserved student "
                f"{entry['StudentId']} (queue position was {entry['BookingState']}). Due date: {due}."
            )
            log_operation("reservation_fulfilled", entry["StudentId"], f"book={bid}")
            break
        reorder_reservation_queue(conn, bid)
        return notice

    def reserve_book(self, student_id, book_id):
        """Join the reservation queue for an out-of-stock book. Returns (success, message)."""
        sid, bid, err = self._normalize(student_id, book_id)
        if err:
            return False, err
        try:
            with db_manager.transaction() as conn:
                _require_user(conn, sid)
                book = _require_book(conn, bid)
                if query_on(
                    conn,
                    "SELECT rowid AS rid FROM user_book WHERE StudentId = ? AND BookId = ? AND BorrowState = 1",
                    (sid, bid),
                ):
                    raise BusinessRuleError("You currently have this book on loan.")
                existing = query_on(
                    conn,
                    "SELECT BookingState FROM user_book WHERE StudentId = ? AND BookId = ? "
                    "AND BorrowState = 0 AND BookingState > 0",
                    (sid, bid),
                )
                if existing:
                    raise BusinessRuleError(
                        f"You are already in the reservation queue (position {existing[0]['BookingState']})."
                    )
                if book["NumCanBorrow"] > 0:
                    raise BusinessRuleError("This book is currently available. Please borrow it instead.")
                queued = query_on(
                    conn,
                    "SELECT COUNT(*) AS c FROM user_book WHERE BookId = ? AND BorrowState = 0 AND BookingState > 0",
                    (bid,),
                )[0]["c"]
                if queued >= book["NumStorage"]:
                    raise BusinessRuleError("The reservation queue for this book is full.")
                position = queued + 1
                update_on(
                    conn,
                    "INSERT INTO user_book (StudentId, BookId, BorrowTime, BorrowState, BookingState) "
                    "VALUES (?, ?, ?, 0, ?)",
                    (sid, bid, _today_str(), position),
                )
                update_on(
                    conn,
                    "UPDATE book SET NumBookinged = NumBookinged + 1, UpdateTime = CURRENT_TIMESTAMP "
                    "WHERE BookId = ?",
                    (bid,),
                )
        except BusinessRuleError as exc:
            return False, str(exc)
        except DatabaseError:
            return False, "Reservation failed because of a database error. Please try again."
        log_operation("reserve", sid, f"book={bid} queue={position}")
        return True, f"Reservation successful! Your queue number for '{book['BookName']}' is {position}."

    def cancel_reservation(self, student_id, book_id):
        sid, bid, err = self._normalize(student_id, book_id)
        if err:
            return False, err
        try:
            with db_manager.transaction() as conn:
                rows = query_on(
                    conn,
                    "SELECT rowid AS rid FROM user_book WHERE StudentId = ? AND BookId = ? "
                    "AND BorrowState = 0 AND BookingState > 0",
                    (sid, bid),
                )
                if not rows:
                    raise BusinessRuleError("No active reservation found for this book.")
                update_on(conn, "DELETE FROM user_book WHERE rowid = ?", (rows[0]["rid"],))
                reorder_reservation_queue(conn, bid)
        except BusinessRuleError as exc:
            return False, str(exc)
        except DatabaseError:
            return False, "Cancellation failed because of a database error."
        log_operation("cancel_reservation", sid, f"book={bid}")
        return True, "Reservation cancelled."

    def get_user_history(self, student_id):
        """Return {'borrowed': [...], 'reserved': [...], 'returned': [...]} for a user."""
        result = {"borrowed": [], "reserved": [], "returned": []}
        sid = _clean(student_id)
        try:
            rows = db_manager.execute_query(
                "SELECT ub.rowid AS rid, ub.BookId, ub.BorrowTime, ub.ReturnTime, ub.BorrowState, "
                "ub.BookingState, b.BookName FROM user_book ub JOIN book b ON b.BookId = ub.BookId "
                "WHERE ub.StudentId = ? ORDER BY ub.rowid DESC",
                (sid,),
            )
        except DatabaseError:
            return result
        for row in rows:
            if int(row["BorrowState"] or 0) == 1:
                result["borrowed"].append(_annotate_loan(row))
            elif int(row["BookingState"] or 0) > 0:
                result["reserved"].append(row)
            else:
                result["returned"].append(row)
        return result

    def get_all_active_loans(self):
        try:
            rows = db_manager.execute_query(
                "SELECT ub.StudentId, ub.BookId, ub.BorrowTime, b.BookName FROM user_book ub "
                "JOIN book b ON b.BookId = ub.BookId WHERE ub.BorrowState = 1 ORDER BY ub.BorrowTime"
            )
        except DatabaseError:
            return []
        return [_annotate_loan(r) for r in rows]

    def get_all_reservations(self):
        try:
            return db_manager.execute_query(
                "SELECT ub.StudentId, ub.BookId, ub.BookingState AS QueueNumber, b.BookName FROM user_book ub "
                "JOIN book b ON b.BookId = ub.BookId WHERE ub.BorrowState = 0 AND ub.BookingState > 0 "
                "ORDER BY ub.BookId, ub.BookingState"
            )
        except DatabaseError:
            return []

    def count_active_loans(self):
        try:
            return db_manager.execute_query("SELECT COUNT(*) AS c FROM user_book WHERE BorrowState = 1")[0]["c"]
        except DatabaseError:
            return 0

    def count_active_reservations(self):
        try:
            return db_manager.execute_query(
                "SELECT COUNT(*) AS c FROM user_book WHERE BorrowState = 0 AND BookingState > 0"
            )[0]["c"]
        except DatabaseError:
            return 0

    def count_overdue_loans(self):
        return sum(1 for loan in self.get_all_active_loans() if loan.get("Overdue"))


borrow_service = BorrowService()
