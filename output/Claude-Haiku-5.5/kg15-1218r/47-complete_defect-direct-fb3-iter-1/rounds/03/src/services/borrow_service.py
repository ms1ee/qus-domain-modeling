"""Circulation service: borrowing, returning, reservations and status queries."""
from datetime import date, datetime, timedelta

from config.settings import LOAN_PERIOD_DAYS, MAX_BORROW_LIMIT
from models.records import Record
from services.auth_service import auth_service
from utils.database import BusinessRuleError, db_manager, safe_operation
from utils.logger import log_operation
from utils.validators import validator

DB_FAILURE = "Operation failed due to a database error. No changes were made."


def _clean(value):
    return "" if value is None else str(value).strip()


def _now_text():
    return datetime.now().strftime("%Y-%m-%d %H:%M:%S")


def _user_field(user, name):
    """Read a field from a Record/dict or an object with attributes."""
    try:
        return user[name]
    except (KeyError, TypeError, IndexError):
        return getattr(user, name, None)


def _is_admin(user):
    try:
        return int(_user_field(user, "IsAdmin") or 0) == 1
    except (TypeError, ValueError):
        return False


def _one(conn, sql, params=()):
    rows = conn.execute(sql, params).fetchall()
    return rows[0] if rows else None


def _count_active_loans(conn, student_id):
    row = _one(conn, "SELECT COUNT(*) AS cnt FROM user_book "
                     "WHERE StudentId = ? AND BorrowState = 1", (student_id,))
    return int(row["cnt"]) if row else 0


def _book_title(conn, book_id):
    row = _one(conn, "SELECT BookName FROM book WHERE BookId = ?", (book_id,))
    return row["BookName"] if row else book_id


def _due_date(borrow_text):
    try:
        start = datetime.strptime(str(borrow_text)[:10], "%Y-%m-%d").date()
    except ValueError:
        return None
    return start + timedelta(days=LOAN_PERIOD_DAYS)


def _annotate_loan(record):
    due = _due_date(record.get("BorrowTime"))
    record["DueDate"] = due.isoformat() if due else "-"
    record["Overdue"] = bool(due and date.today() > due)
    return record


def _validate_ids(student_id, book_id):
    ok, error = validator.validate_student_id(student_id)
    if not ok:
        return False, error
    return validator.validate_book_id(book_id)


class BorrowService:
    """Business rules for circulation. All state changes run inside transactions."""

    @safe_operation(DB_FAILURE)
    def borrow_book(self, student_id, book_id):
        """Borrow a book. Returns (bool success, str message)."""
        sid = _clean(student_id)
        bid = _clean(book_id)
        ok, error = _validate_ids(sid, bid)
        if not ok:
            return False, error
        # Authentication check: a user must be logged in, and regular users
        # may only borrow on their own account.
        current = auth_service.current_user
        if current is None:
            return False, "You must be logged in to borrow books."
        current_sid = _clean(_user_field(current, "StudentId"))
        if not _is_admin(current) and current_sid != sid:
            return False, "You can only borrow books on your own account."
        with db_manager.transaction() as conn:
            user = _one(conn, "SELECT StudentId FROM user WHERE StudentId = ?", (sid,))
            if user is None:
                raise BusinessRuleError(f"Student ID '{sid}' does not exist.")
            book = _one(conn, "SELECT * FROM book WHERE BookId = ?", (bid,))
            if book is None:
                raise BusinessRuleError(f"Book ID '{bid}' does not exist.")
            if _count_active_loans(conn, sid) >= MAX_BORROW_LIMIT:
                raise BusinessRuleError(
                    f"Borrowing limit reached: a student may borrow at most {MAX_BORROW_LIMIT} books at a time.")
            duplicate = _one(conn, "SELECT id FROM user_book "
                                   "WHERE StudentId = ? AND BookId = ? AND BorrowState = 1", (sid, bid))
            if duplicate is not None:
                raise BusinessRuleError("This student already has this book on loan.")
            available = int(book["NumCanBorrow"])
            if available <= 0:
                raise BusinessRuleError(
                    f"Insufficient stock: no copies of '{book['BookName']}' are available. "
                    "You can reserve it instead.")
            conn.execute(
                "INSERT INTO user_book (StudentId, BookId, BorrowTime, ReturnTime, BorrowState, BookingState) "
                "VALUES (?, ?, ?, NULL, 1, 0)", (sid, bid, _now_text()))
            conn.execute(
                "UPDATE book SET NumCanBorrow = NumCanBorrow - 1, UpdateTime = CURRENT_TIMESTAMP "
                "WHERE BookId = ?", (bid,))
            title = book["BookName"]
        due = (datetime.now() + timedelta(days=LOAN_PERIOD_DAYS)).strftime("%Y-%m-%d")
        log_operation("borrow book", auth_service.current_student_id(),
                      f"student={sid} book={bid}")
        return True, (f"Borrow successful: '{title}' (ID: {bid}). Due date: {due}. "
                      f"Remaining available copies: {available - 1}.")

    def _fulfil_next_reservation(self, conn, book_id, now):
        """Assign a freed copy to the first eligible reservation in the queue."""
        candidates = conn.execute(
            "SELECT id, StudentId, BookingState FROM user_book "
            "WHERE BookId = ? AND BorrowState = 0 AND BookingState > 0 "
            "ORDER BY BookingState ASC, id ASC", (book_id,)).fetchall()
        for cand in candidates:
            if _count_active_loans(conn, cand["StudentId"]) >= MAX_BORROW_LIMIT:
                continue
            position = int(cand["BookingState"])
            conn.execute(
                "UPDATE user_book SET BorrowState = 1, BookingState = 0, BorrowTime = ?, "
                "ReturnTime = NULL, UpdateTime = CURRENT_TIMESTAMP WHERE id = ?",
                (now, cand["id"]))
            conn.execute(
                "UPDATE user_book SET BookingState = BookingState - 1, UpdateTime = CURRENT_TIMESTAMP "
                "WHERE BookId = ? AND BorrowState = 0 AND BookingState > ?", (book_id, position))
            conn.execute(
                "UPDATE book SET NumCanBorrow = NumCanBorrow - 1, "
                "NumBookinged = CASE WHEN NumBookinged > 0 THEN NumBookinged - 1 ELSE 0 END "
                "WHERE BookId = ?", (book_id,))
            log_operation("reservation fulfilled", "system",
                          f"book={book_id} student={cand['StudentId']} queue={position}")
            return (f"Next reader in the queue (student {cand['StudentId']}, position {position}) "
                    "has been assigned the copy.")
        return None

    @safe_operation(DB_FAILURE)
    def return_book(self, student_id, book_id):
        """Return a borrowed book. Returns (bool success, str message)."""
        sid = _clean(student_id)
        bid = _clean(book_id)
        ok, error = _validate_ids(sid, bid)
        if not ok:
            return False, error
        with db_manager.transaction() as conn:
            loan = _one(conn, "SELECT id FROM user_book "
                              "WHERE StudentId = ? AND BookId = ? AND BorrowState = 1", (sid, bid))
            if loan is None:
                raise BusinessRuleError("No active loan found for this student and book.")
            now = _now_text()
            conn.execute(
                "UPDATE user_book SET BorrowState = 0, ReturnTime = ?, UpdateTime = CURRENT_TIMESTAMP "
                "WHERE id = ?", (now, loan["id"]))
            conn.execute(
                "UPDATE book SET NumCanBorrow = NumCanBorrow + 1, UpdateTime = CURRENT_TIMESTAMP "
                "WHERE BookId = ?", (bid,))
            title = _book_title(conn, bid)
            notice = self._fulfil_next_reservation(conn, bid, now)
        message = f"Return successful: '{title}' (ID: {bid}). Return time: {now}."
        if notice:
            message += " " + notice
        log_operation("return book", auth_service.current_student_id(),
                      f"student={sid} book={bid}")
        return True, message

    @safe_operation(DB_FAILURE)
    def reserve_book(self, student_id, book_id):
        """Join the reservation queue for a book with no copies available."""
        sid = _clean(student_id)
        bid = _clean(book_id)
        ok, error = _validate_ids(sid, bid)
        if not ok:
            return False, error
        with db_manager.transaction() as conn:
            user = _one(conn, "SELECT StudentId FROM user WHERE StudentId = ?", (sid,))
            if user is None:
                raise BusinessRuleError(f"Student ID '{sid}' does not exist.")
            book = _one(conn, "SELECT * FROM book WHERE BookId = ?", (bid,))
            if book is None:
                raise BusinessRuleError(f"Book ID '{bid}' does not exist.")
            if int(book["NumCanBorrow"]) > 0:
                raise BusinessRuleError(
                    "Copies are available now. Please borrow the book instead of reserving it.")
            existing = _one(conn, "SELECT BorrowState, BookingState FROM user_book "
                                  "WHERE StudentId = ? AND BookId = ? "
                                  "AND (BorrowState = 1 OR BookingState > 0)", (sid, bid))
            if existing is not None:
                if int(existing["BorrowState"]) == 1:
                    raise BusinessRuleError("You already have this book on loan.")
                raise BusinessRuleError(
                    f"You already have a reservation for this book (queue number {existing['BookingState']}).")
            capacity = int(book["NumStorage"])
            queued = int(book["NumBookinged"])
            if queued >= capacity:
                raise BusinessRuleError(
                    f"The reservation queue for this book is full (maximum {capacity}).")
            position = queued + 1
            now = _now_text()
            conn.execute(
                "INSERT INTO user_book (StudentId, BookId, BorrowTime, ReturnTime, BorrowState, BookingState) "
                "VALUES (?, ?, ?, NULL, 0, ?)", (sid, bid, now, position))
            conn.execute(
                "UPDATE book SET NumBookinged = NumBookinged + 1, UpdateTime = CURRENT_TIMESTAMP "
                "WHERE BookId = ?", (bid,))
            title = book["BookName"]
        log_operation("reserve book", auth_service.current_student_id(),
                      f"student={sid} book={bid} queue={position}")
        return True, (f"Reservation successful for '{title}' (ID: {bid}). "
                      f"Your queue number is {position}.")

    @safe_operation(DB_FAILURE)
    def cancel_reservation(self, student_id, book_id):
        """Cancel a reservation and close the gap in the queue."""
        sid = _clean(student_id)
        bid = _clean(book_id)
        ok, error = _validate_ids(sid, bid)
        if not ok:
            return False, error
        with db_manager.transaction() as conn:
            res = _one(conn, "SELECT id, BookingState FROM user_book "
                             "WHERE StudentId = ? AND BookId = ? AND BorrowState = 0 AND BookingState > 0",
                       (sid, bid))
            if res is None:
                raise BusinessRuleError("You have no reservation for this book.")
            position = int(res["BookingState"])
            conn.execute("DELETE FROM user_book WHERE id = ?", (res["id"],))
            conn.execute(
                "UPDATE user_book SET BookingState = BookingState - 1, UpdateTime = CURRENT_TIMESTAMP "
                "WHERE BookId = ? AND BorrowState = 0 AND BookingState > ?", (bid, position))
            conn.execute(
                "UPDATE book SET NumBookinged = CASE WHEN NumBookinged > 0 THEN NumBookinged - 1 ELSE 0 END "
                "WHERE BookId = ?", (bid,))
        log_operation("cancel reservation", auth_service.current_student_id(),
                      f"student={sid} book={bid}")
        return True, "Reservation cancelled successfully."

    def get_user_records(self, student_id):
        """Return current loans, reservations and past records for a user."""
        sid = _clean(student_id)
        rows = db_manager.execute_query(
            "SELECT ub.id, ub.BookId, b.BookName, ub.BorrowTime, ub.ReturnTime, "
            "ub.BorrowState, ub.BookingState FROM user_book ub "
            "LEFT JOIN book b ON b.BookId = ub.BookId "
            "WHERE ub.StudentId = ? ORDER BY ub.BorrowTime DESC, ub.id DESC", (sid,))
        result = {"current": [], "reservations": [], "history": []}
        for row in rows:
            rec = Record(row)
            if int(rec["BorrowState"] or 0) == 1:
                result["current"].append(_annotate_loan(rec))
            elif int(rec["BookingState"] or 0) > 0:
                result["reservations"].append(rec)
            else:
                result["history"].append(rec)
        return result

    def get_book_status(self, book_id):
        """Return book details with its current loans and reservation queue, or None."""
        bid = _clean(book_id)
        rows = db_manager.execute_query("SELECT * FROM book WHERE BookId = ?", (bid,))
        if not rows:
            return None
        loans = db_manager.execute_query(
            "SELECT ub.StudentId, u.Name, ub.BorrowTime FROM user_book ub "
            "LEFT JOIN user u ON u.StudentId = ub.StudentId "
            "WHERE ub.BookId = ? AND ub.BorrowState = 1 ORDER BY ub.BorrowTime", (bid,))
        queue = db_manager.execute_query(
            "SELECT ub.StudentId, u.Name, ub.BookingState AS QueueNumber, ub.BorrowTime AS ReservedAt "
            "FROM user_book ub LEFT JOIN user u ON u.StudentId = ub.StudentId "
            "WHERE ub.BookId = ? AND ub.BorrowState = 0 AND ub.BookingState > 0 "
            "ORDER BY ub.BookingState", (bid,))
        return {
            "book": Record(rows[0]),
            "loans": [_annotate_loan(Record(r)) for r in loans],
            "reservations": [Record(r) for r in queue],
        }

    def get_active_loans(self):
        """All current loans with borrower and book names."""
        rows = db_manager.execute_query(
            "SELECT ub.id, ub.StudentId, u.Name, ub.BookId, b.BookName, ub.BorrowTime "
            "FROM user_book ub JOIN book b ON b.BookId = ub.BookId "
            "LEFT JOIN user u ON u.StudentId = ub.StudentId "
            "WHERE ub.BorrowState = 1 ORDER BY ub.BorrowTime, ub.id")
        return [_annotate_loan(Record(r)) for r in rows]

    def get_reservation_queue(self):
        """All reservations ordered by book and queue position."""
        rows = db_manager.execute_query(
            "SELECT ub.StudentId, u.Name, ub.BookId, b.BookName, "
            "ub.BookingState AS QueueNumber, ub.BorrowTime AS ReservedAt "
            "FROM user_book ub JOIN book b ON b.BookId = ub.BookId "
            "LEFT JOIN user u ON u.StudentId = ub.StudentId "
            "WHERE ub.BorrowState = 0 AND ub.BookingState > 0 "
            "ORDER BY ub.BookId, ub.BookingState")
        return [Record(r) for r in rows]


borrow_service = BorrowService()
