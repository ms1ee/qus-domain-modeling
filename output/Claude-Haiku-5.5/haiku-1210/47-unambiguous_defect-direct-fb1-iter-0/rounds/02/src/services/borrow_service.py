"""Circulation service: borrowing, returning, reservations and loan records."""

from datetime import date, datetime, timedelta

from config.settings import BORROW_LIMIT_ADMIN, BORROW_LIMIT_USER, LOAN_PERIOD_DAYS
from services.auth_service import auth_service
from utils.database import DatabaseError, db_manager
from utils.logger import log_operation, log_system_event
from utils.validators import validator


def today_str():
    return date.today().isoformat()


def calculate_due_date(borrow_date):
    start = datetime.strptime(str(borrow_date)[:10], "%Y-%m-%d").date()
    return (start + timedelta(days=LOAN_PERIOD_DAYS)).isoformat()


def is_overdue(borrow_date, today=None):
    """True if the loan period for borrow_date has expired."""
    try:
        due = date.fromisoformat(calculate_due_date(borrow_date))
    except (TypeError, ValueError):
        return False
    return (today or date.today()) > due


def _ids_valid(student_id, book_id):
    ok, msg = validator.validate_student_id(student_id)
    if not ok:
        return False, msg
    ok, msg = validator.validate_book_id(book_id)
    if not ok:
        return False, msg
    return True, ""


def _identity_error(student_id):
    current = auth_service.current_user
    if current and not auth_service.is_admin() and current.get("StudentId") != student_id:
        log_operation("IDENTITY_MISMATCH", current.get("StudentId"),
                      f"attempted circulation for {student_id}")
        return "Identity check failed: you can only manage your own borrowing records."
    return None


class BorrowService:
    """Stock model: NumStorage is the current stock quantity and NumCanBorrow the
    available quantity. Borrowing decreases both by 1 and returning increases both by 1.
    Total copies = NumStorage + copies on loan."""

    @staticmethod
    def borrow_limit_for(is_admin):
        return BORROW_LIMIT_ADMIN if is_admin else BORROW_LIMIT_USER

    # ----- transaction helpers ----------------------------------------------
    def _record(self, conn, sid, bid):
        rows = db_manager.tx_query(
            conn, "SELECT * FROM user_book WHERE StudentId = ? AND BookId = ?", (sid, bid)
        )
        return rows[0] if rows else None

    def _active_count(self, conn, sid):
        rows = db_manager.tx_query(
            conn, "SELECT COUNT(*) AS c FROM user_book WHERE StudentId = ? AND BorrowState = 1", (sid,)
        )
        return int(rows[0]["c"])

    def _loans_for_book(self, conn, bid):
        rows = db_manager.tx_query(
            conn, "SELECT COUNT(*) AS c FROM user_book WHERE BookId = ? AND BorrowState = 1", (bid,)
        )
        return int(rows[0]["c"])

    def _queue(self, conn, bid):
        return db_manager.tx_query(
            conn,
            "SELECT StudentId, BookingState FROM user_book WHERE BookId = ? AND BookingState > 0 "
            "ORDER BY BookingState",
            (bid,),
        )

    def _book(self, conn, bid):
        rows = db_manager.tx_query(conn, "SELECT * FROM book WHERE BookId = ?", (bid,))
        return rows[0] if rows else None

    # ----- borrowing ---------------------------------------------------------
    def borrow_book(self, student_id, book_id):
        sid = str(student_id or "").strip()
        bid = str(book_id or "").strip()
        ok, msg = _ids_valid(sid, bid)
        if not ok:
            return False, msg
        problem = _identity_error(sid)
        if problem:
            return False, problem
        try:
            with db_manager.transaction() as conn:
                ok, msg = self._borrow_in_tx(conn, sid, bid, today_str())
        except DatabaseError:
            return False, "Borrowing failed because of a database error. No changes were made."
        if ok:
            log_operation("BORROW", sid, f"book_id={bid}")
        return ok, msg

    def _borrow_in_tx(self, conn, sid, bid, today):
        users = db_manager.tx_query(conn, "SELECT StudentId, Name, IsAdmin FROM user WHERE StudentId = ?",
                                    (sid,))
        if not users:
            return False, "Identity check failed: this student ID is not registered."
        user = users[0]
        book = self._book(conn, bid)
        if book is None:
            return False, f"Book ID '{bid}' was not found in the catalogue."
        title = book["BookName"]
        record = self._record(conn, sid, bid)
        if record and record["BorrowState"] == 1:
            return False, (f"Duplicate borrowing: '{title}' is already on loan to {sid} "
                           f"(due {calculate_due_date(record['BorrowTime'])}).")
        limit = self.borrow_limit_for(int(user["IsAdmin"] or 0) == 1)
        active = self._active_count(conn, sid)
        if active >= limit:
            return False, f"Borrowing limit reached: {active} of {limit} allowed books are on loan."
        available = int(book["NumCanBorrow"])
        my_position = int(record["BookingState"] or 0) if record else 0
        queue = self._queue(conn, bid)
        if available <= 0:
            return False, f"Insufficient stock: no copies of '{title}' are available. You may reserve it."
        if my_position:
            if my_position > available:
                return False, (f"Your reservation is number {my_position}; earlier reservations have "
                               f"priority for the {available} available copy(ies).")
        elif available <= len(queue):
            return False, f"All available copies of '{title}' are reserved for users in the queue."
        if my_position:
            db_manager.tx_update(conn, "UPDATE user_book SET BookingState = 0 WHERE StudentId = ? AND BookId = ?",
                                 (sid, bid))
            db_manager.tx_update(conn, "UPDATE user_book SET BookingState = BookingState - 1 "
                                       "WHERE BookId = ? AND BookingState > ?", (bid, my_position))
            db_manager.tx_update(conn, "UPDATE book SET NumBookinged = MAX(NumBookinged - 1, 0) "
                                       "WHERE BookId = ?", (bid,))
        db_manager.tx_update(conn, "UPDATE book SET NumStorage = NumStorage - 1, "
                                   "NumCanBorrow = NumCanBorrow - 1 "
                                   "WHERE BookId = ? AND NumCanBorrow > 0", (bid,))
        if record:
            db_manager.tx_update(
                conn,
                "UPDATE user_book SET BorrowState = 1, BorrowTime = ?, ReturnTime = NULL, BookingState = 0 "
                "WHERE StudentId = ? AND BookId = ?",
                (today, sid, bid),
            )
        else:
            db_manager.tx_update(
                conn,
                "INSERT INTO user_book (StudentId, BookId, BorrowTime, ReturnTime, BorrowState, BookingState) "
                "VALUES (?, ?, ?, NULL, 1, 0)",
                (sid, bid, today),
            )
        due = calculate_due_date(today)
        return True, (f"Borrow successful: '{title}' (ID: {bid}) for {sid}. Borrow date {today}, "
                      f"due date {due}. Stock quantity now {available - 1}.")

    # ----- returning ---------------------------------------------------------
    def return_book(self, student_id, book_id):
        sid = str(student_id or "").strip()
        bid = str(book_id or "").strip()
        ok, msg = _ids_valid(sid, bid)
        if not ok:
            return False, msg
        problem = _identity_error(sid)
        if problem:
            return False, problem
        try:
            with db_manager.transaction() as conn:
                ok, msg = self._return_in_tx(conn, sid, bid, today_str())
        except DatabaseError:
            return False, "Return failed because of a database error. No changes were made."
        if ok:
            log_operation("RETURN", sid, f"book_id={bid}")
        return ok, msg

    def _return_in_tx(self, conn, sid, bid, today):
        record = self._record(conn, sid, bid)
        if not record or record["BorrowState"] != 1:
            return False, f"Return failed: book '{bid}' is not currently on loan to {sid}."
        book = self._book(conn, bid)
        if book is None:
            return False, "Return failed: the book record no longer exists."
        title = book["BookName"]
        borrow_day = str(record["BorrowTime"])[:10]
        return_day = max(today, borrow_day)
        late = is_overdue(borrow_day, date.fromisoformat(return_day))
        db_manager.tx_update(
            conn,
            "UPDATE user_book SET BorrowState = 0, ReturnTime = ?, BookingState = 0 "
            "WHERE StudentId = ? AND BookId = ?",
            (return_day, sid, bid),
        )
        db_manager.tx_update(
            conn,
            "INSERT INTO borrow_history (StudentId, BookId, BorrowTime, ReturnTime) VALUES (?, ?, ?, ?)",
            (sid, bid, borrow_day, return_day),
        )
        db_manager.tx_update(conn, "UPDATE book SET NumStorage = NumStorage + 1, "
                                   "NumCanBorrow = NumCanBorrow + 1 WHERE BookId = ?", (bid,))
        new_stock = int(book["NumStorage"]) + 1
        msg = (f"Return successful: '{title}' (ID: {bid}) returned on {return_day}. "
               f"Stock quantity now {new_stock}.")
        if late:
            msg += f" Note: returned after the due date ({calculate_due_date(borrow_day)})."
        head = db_manager.tx_query(
            conn,
            "SELECT ub.StudentId, ub.BookingState, u.Name FROM user_book ub "
            "JOIN user u ON u.StudentId = ub.StudentId "
            "WHERE ub.BookId = ? AND ub.BookingState > 0 ORDER BY ub.BookingState LIMIT 1",
            (bid,),
        )
        if head:
            nxt = head[0]
            msg += (f" Reservation queue: {nxt['Name']} ({nxt['StudentId']}) is first in line "
                    "and has been notified.")
            log_system_event("RESERVATION_NOTICE", f"book {bid} available; notified {nxt['StudentId']}")
        return True, msg

    # ----- reservations ------------------------------------------------------
    def reserve_book(self, student_id, book_id):
        sid = str(student_id or "").strip()
        bid = str(book_id or "").strip()
        ok, msg = _ids_valid(sid, bid)
        if not ok:
            return False, msg
        problem = _identity_error(sid)
        if problem:
            return False, problem
        result = None
        try:
            with db_manager.transaction() as conn:
                result = self._reserve_in_tx(conn, sid, bid, today_str())
        except DatabaseError:
            return False, "Reservation failed because of a database error. No changes were made."
        if result[0]:
            log_operation("RESERVE", sid, f"book_id={bid}")
        return result

    def _reserve_in_tx(self, conn, sid, bid, today):
        users = db_manager.tx_query(conn, "SELECT StudentId FROM user WHERE StudentId = ?", (sid,))
        if not users:
            return False, "Identity check failed: this student ID is not registered."
        book = self._book(conn, bid)
        if book is None:
            return False, f"Book ID '{bid}' was not found in the catalogue."
        title = book["BookName"]
        record = self._record(conn, sid, bid)
        if record and record["BorrowState"] == 1:
            return False, f"You already have '{title}' on loan; a reservation is not needed."
        if record and record["BookingState"]:
            return False, (f"You are already in the reservation queue for '{title}' "
                           f"(queue number {record['BookingState']}).")
        if int(book["NumCanBorrow"]) > 0:
            return False, f"Copies of '{title}' are available. Please borrow the book directly."
        total_copies = int(book["NumStorage"]) + self._loans_for_book(conn, bid)
        if total_copies <= 0:
            return False, "Reservation not possible: the book has no copies in the collection."
        queue = self._queue(conn, bid)
        if len(queue) >= total_copies:
            return False, "The reservation queue is full (reservations cannot exceed the number of copies)."
        position = len(queue) + 1
        if record:
            db_manager.tx_update(
                conn,
                "UPDATE user_book SET BorrowState = 0, BorrowTime = ?, ReturnTime = NULL, BookingState = ? "
                "WHERE StudentId = ? AND BookId = ?",
                (today, position, sid, bid),
            )
        else:
            db_manager.tx_update(
                conn,
                "INSERT INTO user_book (StudentId, BookId, BorrowTime, ReturnTime, BorrowState, BookingState) "
                "VALUES (?, ?, ?, NULL, 0, ?)",
                (sid, bid, today, position),
            )
        db_manager.tx_update(conn, "UPDATE book SET NumBookinged = NumBookinged + 1 WHERE BookId = ?", (bid,))
        return True, f"Reservation successful for '{title}' (ID: {bid}). Your queue number is {position}."

    def cancel_reservation(self, student_id, book_id):
        sid = str(student_id or "").strip()
        bid = str(book_id or "").strip()
        ok, msg = _ids_valid(sid, bid)
        if not ok:
            return False, msg
        problem = _identity_error(sid)
        if problem:
            return False, problem
        result = None
        try:
            with db_manager.transaction() as conn:
                record = self._record(conn, sid, bid)
                if not record or not record["BookingState"]:
                    result = (False, "You do not have a reservation for this book.")
                else:
                    position = int(record["BookingState"])
                    db_manager.tx_update(conn, "UPDATE user_book SET BookingState = 0 "
                                               "WHERE StudentId = ? AND BookId = ?", (sid, bid))
                    db_manager.tx_update(conn, "UPDATE user_book SET BookingState = BookingState - 1 "
                                               "WHERE BookId = ? AND BookingState > ?", (bid, position))
                    db_manager.tx_update(conn, "UPDATE book SET NumBookinged = MAX(NumBookinged - 1, 0) "
                                               "WHERE BookId = ?", (bid,))
                    db_manager.tx_update(conn, "DELETE FROM user_book WHERE StudentId = ? AND BookId = ? "
                                               "AND BorrowState = 0 AND ReturnTime IS NULL", (sid, bid))
                    result = (True, "Reservation cancelled. Queue positions have been updated.")
        except DatabaseError:
            return False, "Cancellation failed because of a database error. No changes were made."
        if result[0]:
            log_operation("CANCEL_RESERVATION", sid, f"book_id={bid}")
        return result

    # ----- queries -----------------------------------------------------------
    def get_user_records(self, student_id):
        """Return {'borrowed': [...], 'reservations': [...], 'history': [...]} for a user."""
        sid = str(student_id or "").strip()
        rows = db_manager.execute_query(
            "SELECT ub.StudentId, ub.BookId, ub.BorrowTime, ub.ReturnTime, ub.BorrowState, "
            "ub.BookingState, COALESCE(b.BookName, '(deleted book)') AS BookName, b.NumCanBorrow "
            "FROM user_book ub LEFT JOIN book b ON b.BookId = ub.BookId "
            "WHERE ub.StudentId = ? ORDER BY ub.BorrowTime DESC",
            (sid,),
        )
        borrowed = []
        reservations = []
        for row in rows:
            if row["BorrowState"] == 1:
                row["DueDate"] = calculate_due_date(row["BorrowTime"])
                row["Overdue"] = is_overdue(row["BorrowTime"])
                borrowed.append(row)
            elif row["BookingState"]:
                row["Ready"] = int(row["BookingState"]) <= int(row["NumCanBorrow"] or 0)
                reservations.append(row)
        history = db_manager.execute_query(
            "SELECT h.BookId, COALESCE(b.BookName, '(deleted book)') AS BookName, h.BorrowTime, h.ReturnTime "
            "FROM borrow_history h LEFT JOIN book b ON b.BookId = h.BookId "
            "WHERE h.StudentId = ? ORDER BY h.HistoryId DESC",
            (sid,),
        )
        return {"borrowed": borrowed, "reservations": reservations, "history": history}

    def get_active_loans(self):
        rows = db_manager.execute_query(
            "SELECT ub.StudentId, u.Name, ub.BookId, COALESCE(b.BookName, '(deleted book)') AS BookName, "
            "ub.BorrowTime FROM user_book ub "
            "JOIN user u ON u.StudentId = ub.StudentId "
            "LEFT JOIN book b ON b.BookId = ub.BookId "
            "WHERE ub.BorrowState = 1 ORDER BY ub.BorrowTime, ub.StudentId"
        )
        for row in rows:
            row["DueDate"] = calculate_due_date(row["BorrowTime"])
            row["Overdue"] = is_overdue(row["BorrowTime"])
        return rows

    def get_overdue_loans(self):
        return [loan for loan in self.get_active_loans() if loan["Overdue"]]

    def get_reservation_queues(self):
        return db_manager.execute_query(
            "SELECT ub.BookId, COALESCE(b.BookName, '(deleted book)') AS BookName, ub.BookingState AS QueueNo, "
            "ub.StudentId, u.Name FROM user_book ub "
            "JOIN user u ON u.StudentId = ub.StudentId "
            "LEFT JOIN book b ON b.BookId = ub.BookId "
            "WHERE ub.BookingState > 0 ORDER BY ub.BookId, ub.BookingState"
        )


borrow_service = BorrowService()
