"""Circulation management: borrowing, returning, reservations and loan records."""
from datetime import date, datetime, timedelta

from config.settings import BORROW_LIMITS, LOAN_PERIOD_DAYS
from utils.database import db_manager, DatabaseError
from utils.logger import log_error, log_operation

HEAD_SQL = ("SELECT StudentId FROM user_book WHERE BookId = ? AND BookingState > 0 "
            "ORDER BY BookingState ASC LIMIT 1")
CIRC_SQL = ("SELECT ub.StudentId, ub.BookId, b.BookName, ub.BorrowTime, ub.ReturnTime, "
            "ub.BorrowState, ub.BookingState FROM user_book ub "
            "JOIN book b ON b.BookId = ub.BookId")


def _norm(value):
    return "" if value is None else str(value).strip()


def _today():
    return date.today().isoformat()


def _due_date(borrow_time):
    """Return the due date (date) for a borrow date string, or None."""
    try:
        start = datetime.strptime(str(borrow_time)[:10], "%Y-%m-%d").date()
    except (ValueError, TypeError):
        return None
    return start + timedelta(days=LOAN_PERIOD_DAYS)


class BorrowService:
    # ------------------------------------------------------------------ helpers
    @staticmethod
    def _record(tx, sid, bid):
        rows = tx.query("SELECT * FROM user_book WHERE StudentId = ? AND BookId = ?", (sid, bid))
        return rows[0] if rows else None

    @staticmethod
    def _queue_position(tx, bid, sid):
        rows = tx.query("SELECT StudentId FROM user_book WHERE BookId = ? AND BookingState > 0 "
                        "ORDER BY BookingState ASC", (bid,))
        for index, row in enumerate(rows, start=1):
            if row["StudentId"] == sid:
                return index
        return 0

    @staticmethod
    def _decorate(row):
        due = _due_date(row["BorrowTime"]) if row["BorrowState"] == 1 else None
        overdue = bool(due and date.today() > due)
        if row["BorrowState"] == 1:
            status = "Overdue" if overdue else "On loan"
        elif row["BookingState"] and row["BookingState"] > 0:
            status = f"Reserved (queue no. {row['BookingState']})"
        else:
            status = "Returned"
        item = dict(row)
        item["due_date"] = due.isoformat() if due else None
        item["overdue"] = overdue
        item["Status"] = status
        return item

    # ------------------------------------------------------------ borrow/return
    def borrow_book(self, student_id, book_id):
        sid, bid = _norm(student_id), _norm(book_id)
        if not sid or not bid:
            return False, "Student ID and Book ID are required."
        try:
            with db_manager.transaction() as tx:
                return self._borrow_in_tx(tx, sid, bid)
        except DatabaseError as exc:
            log_error("borrow_book", f"{sid}/{bid}: {exc}")
            return False, f"Borrow failed due to a database error: {exc}"

    def _borrow_in_tx(self, tx, sid, bid):
        users = tx.query("SELECT IsAdmin FROM user WHERE StudentId = ?", (sid,))
        if not users:
            return False, "Identity check failed: this student ID is not registered."
        books = tx.query("SELECT * FROM book WHERE BookId = ?", (bid,))
        if not books:
            return False, f"Book ID '{bid}' does not exist in the catalogue."
        book = books[0]
        row = self._record(tx, sid, bid)
        if row and row["BorrowState"] == 1:
            return False, f"Duplicate borrow: '{book['BookName']}' is already on loan to you."
        limit = BORROW_LIMITS["admin" if users[0]["IsAdmin"] == 1 else "user"]
        active = tx.query("SELECT COUNT(*) AS c FROM user_book "
                          "WHERE StudentId = ? AND BorrowState = 1", (sid,))[0]["c"]
        if active >= limit:
            return False, (f"Borrowing limit reached: you may hold at most {limit} books at once. "
                           f"Return a book first.")
        reserved = bool(row and row["BookingState"] and row["BookingState"] > 0)
        if reserved:
            head = tx.query(HEAD_SQL, (bid,))
            if not head or head[0]["StudentId"] != sid:
                position = self._queue_position(tx, bid, sid)
                return False, (f"You hold a reservation (queue position {position}). "
                               f"It is not your turn yet.")
            if book["NumCanBorrow"] <= 0:
                return False, f"Insufficient stock: no copy of '{book['BookName']}' is ready yet."
        else:
            free = book["NumCanBorrow"] - book["NumBookinged"]
            if free <= 0:
                return False, (f"Insufficient stock: '{book['BookName']}' is out of stock. "
                               f"Use 'Reserve a book' to join the queue.")
        today = _today()
        if row:
            tx.update("UPDATE user_book SET BorrowState = 1, BorrowTime = ?, ReturnTime = NULL, "
                      "BookingState = 0, UpdateTime = CURRENT_TIMESTAMP "
                      "WHERE StudentId = ? AND BookId = ?", (today, sid, bid))
        else:
            tx.update("INSERT INTO user_book (StudentId, BookId, BorrowTime, ReturnTime, "
                      "BorrowState, BookingState) VALUES (?, ?, ?, NULL, 1, 0)", (sid, bid, today))
        if reserved:
            tx.update("UPDATE book SET NumCanBorrow = NumCanBorrow - 1, "
                      "NumBookinged = NumBookinged - 1, UpdateTime = CURRENT_TIMESTAMP "
                      "WHERE BookId = ?", (bid,))
        else:
            tx.update("UPDATE book SET NumCanBorrow = NumCanBorrow - 1, "
                      "UpdateTime = CURRENT_TIMESTAMP WHERE BookId = ?", (bid,))
        log_operation("borrow", sid, f"Borrowed book {bid}")
        due = _due_date(today)
        return True, (f"Borrow successful! '{book['BookName']}' (ID {bid}) was borrowed on {today}. "
                      f"Due date: {due.isoformat()}. Remaining stock: {book['NumCanBorrow'] - 1}.")

    def return_book(self, student_id, book_id):
        sid, bid = _norm(student_id), _norm(book_id)
        if not sid or not bid:
            return False, "Student ID and Book ID are required."
        try:
            with db_manager.transaction() as tx:
                row = tx.query("SELECT * FROM user_book WHERE StudentId = ? AND BookId = ? "
                               "AND BorrowState = 1", (sid, bid))
                if not row:
                    return False, "No active loan found for this student and book."
                books = tx.query("SELECT BookName FROM book WHERE BookId = ?", (bid,))
                if not books:
                    return False, "Book record not found."
                today = _today()
                tx.update("UPDATE user_book SET BorrowState = 0, ReturnTime = ?, "
                          "UpdateTime = CURRENT_TIMESTAMP WHERE StudentId = ? AND BookId = ?",
                          (today, sid, bid))
                tx.update("UPDATE book SET NumCanBorrow = NumCanBorrow + 1, "
                          "UpdateTime = CURRENT_TIMESTAMP WHERE BookId = ?", (bid,))
                head = tx.query(HEAD_SQL, (bid,))
                borrow_time = row[0]["BorrowTime"]
                title = books[0]["BookName"]
        except DatabaseError as exc:
            log_error("return_book", f"{sid}/{bid}: {exc}")
            return False, f"Return failed due to a database error: {exc}"
        message = f"Return successful! '{title}' was returned on {today}."
        due = _due_date(borrow_time)
        if due and date.today() > due:
            message += f" The book was {(date.today() - due).days} day(s) overdue."
        if head:
            next_sid = head[0]["StudentId"]
            message += f" Next in the reservation queue: student {next_sid} (copy held for them)."
            log_operation("reservation_ready", next_sid, f"Copy of book {bid} is available")
        log_operation("return", sid, f"Returned book {bid}")
        return True, message

    # ------------------------------------------------------------- reservations
    def reserve_book(self, student_id, book_id):
        sid, bid = _norm(student_id), _norm(book_id)
        if not sid or not bid:
            return False, "Student ID and Book ID are required."
        try:
            with db_manager.transaction() as tx:
                if not tx.query("SELECT StudentId FROM user WHERE StudentId = ?", (sid,)):
                    return False, "Identity check failed: this student ID is not registered."
                books = tx.query("SELECT * FROM book WHERE BookId = ?", (bid,))
                if not books:
                    return False, f"Book ID '{bid}' does not exist in the catalogue."
                book = books[0]
                row = self._record(tx, sid, bid)
                if row and row["BorrowState"] == 1:
                    return False, "You currently have this book on loan; no reservation needed."
                if row and row["BookingState"] and row["BookingState"] > 0:
                    position = self._queue_position(tx, bid, sid)
                    return False, f"You are already in the reservation queue (position {position})."
                free = book["NumCanBorrow"] - book["NumBookinged"]
                if free > 0:
                    return False, "The book is currently available. Please borrow it directly."
                if book["NumBookinged"] >= book["NumStorage"]:
                    return False, "The reservation queue is full (maximum equals the stock quantity)."
                max_no = tx.query("SELECT COALESCE(MAX(BookingState), 0) AS m FROM user_book "
                                  "WHERE BookId = ?", (bid,))[0]["m"]
                queue_no = int(max_no) + 1
                today = _today()
                if row:
                    tx.update("UPDATE user_book SET BorrowState = 0, BorrowTime = ?, ReturnTime = NULL, "
                              "BookingState = ?, UpdateTime = CURRENT_TIMESTAMP "
                              "WHERE StudentId = ? AND BookId = ?", (today, queue_no, sid, bid))
                else:
                    tx.update("INSERT INTO user_book (StudentId, BookId, BorrowTime, ReturnTime, "
                              "BorrowState, BookingState) VALUES (?, ?, ?, NULL, 0, ?)",
                              (sid, bid, today, queue_no))
                tx.update("UPDATE book SET NumBookinged = NumBookinged + 1, "
                          "UpdateTime = CURRENT_TIMESTAMP WHERE BookId = ?", (bid,))
                position = self._queue_position(tx, bid, sid)
                title = book["BookName"]
        except DatabaseError as exc:
            log_error("reserve_book", f"{sid}/{bid}: {exc}")
            return False, f"Reservation failed due to a database error: {exc}"
        log_operation("reserve", sid, f"Reserved book {bid}, queue position {position}")
        return True, f"Reservation successful for '{title}'. Your queue number is {position}."

    def cancel_reservation(self, student_id, book_id):
        sid, bid = _norm(student_id), _norm(book_id)
        try:
            with db_manager.transaction() as tx:
                row = self._record(tx, sid, bid)
                if not row or not row["BookingState"] or row["BookingState"] <= 0:
                    return False, "You have no active reservation for this book."
                tx.update("DELETE FROM user_book WHERE StudentId = ? AND BookId = ?", (sid, bid))
                tx.update("UPDATE book SET NumBookinged = NumBookinged - 1, "
                          "UpdateTime = CURRENT_TIMESTAMP WHERE BookId = ?", (bid,))
        except DatabaseError as exc:
            log_error("cancel_reservation", f"{sid}/{bid}: {exc}")
            return False, f"Cancellation failed due to a database error: {exc}"
        log_operation("cancel_reservation", sid, f"Cancelled reservation of book {bid}")
        return True, "Reservation cancelled."

    # ------------------------------------------------------------------ queries
    def get_user_circulation(self, student_id):
        rows = db_manager.execute_query(
            CIRC_SQL + " WHERE ub.StudentId = ? ORDER BY ub.BorrowTime DESC", (_norm(student_id),))
        result = {"borrowed": [], "reserved": [], "history": []}
        for row in rows:
            item = self._decorate(row)
            if row["BorrowState"] == 1:
                result["borrowed"].append(item)
            elif row["BookingState"] and row["BookingState"] > 0:
                result["reserved"].append(item)
            elif row["ReturnTime"]:
                result["history"].append(item)
        return result

    def get_active_loans(self):
        rows = db_manager.execute_query(CIRC_SQL + " WHERE ub.BorrowState = 1 ORDER BY ub.BorrowTime")
        return [self._decorate(row) for row in rows]

    def get_reservations(self):
        rows = db_manager.execute_query(
            CIRC_SQL + " WHERE ub.BookingState > 0 ORDER BY ub.BookId, ub.BookingState")
        return [self._decorate(row) for row in rows]


borrow_service = BorrowService()
