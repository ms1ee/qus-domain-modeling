"""Circulation service: borrowing, returning, reserving and loan queries."""
from datetime import date, timedelta

from config import settings
from models.entities import Book, User
from services.auth_service import auth_service
from utils.database import db_manager, fetch_one, DatabaseError
from utils.logger import log_error, log_operation
from utils.validators import validator

DB_ERROR_MSG = "A database error occurred. Please try again (details were logged)."


def _today_str():
    return date.today().isoformat()


def _due_date(borrow_time):
    try:
        return date.fromisoformat(str(borrow_time)) + timedelta(days=settings.LOAN_PERIOD_DAYS)
    except (TypeError, ValueError):
        return None


def _loan_info(borrow_time):
    """Return (due_date_text, status_text) for an active loan."""
    due = _due_date(borrow_time)
    if due is None:
        return "-", "On loan"
    return due.isoformat(), ("OVERDUE" if date.today() > due else "On loan")


class BorrowService:
    # ----- helpers ----------------------------------------------------------
    def _check_access(self, student_id, allow_admin=False):
        cu = auth_service.current_user
        if cu is None:
            return "Authentication required. Please log in first."
        if cu.studentId == student_id:
            return None
        if allow_admin and cu.isAdmin:
            return None
        return "Access denied: you can only operate on your own account."

    @staticmethod
    def _validate_ids(student_id, book_id):
        ok, msg = validator.validate_student_id(student_id)
        if not ok:
            return msg, None
        bid = (book_id or "").strip()
        ok, msg = validator.validate_book_id(bid)
        if not ok:
            return msg, None
        return None, bid

    def _execute(self, student_id, book_id, tx_fn):
        """Run tx_fn(conn, sid, bid) -> (ok, msg, extra) inside one IMMEDIATE transaction."""
        try:
            with db_manager.transaction() as conn:
                ok, msg, extra = tx_fn(conn, student_id, book_id)
        except DatabaseError:
            return False, DB_ERROR_MSG, None
        return ok, msg, extra

    # ----- borrowing --------------------------------------------------------
    def borrow_book(self, student_id, book_id):
        """Borrow a book for the logged-in user. Returns (success, message)."""
        sid = (student_id or "").strip()
        err = self._check_access(sid)
        if err:
            return False, err
        err, bid = self._validate_ids(sid, book_id)
        if err:
            return False, err
        ok, msg, _ = self._execute(sid, bid, self._borrow_tx)
        if ok:
            log_operation("BORROW", sid, f"book_id={bid}")
        return ok, msg

    def _borrow_tx(self, conn, sid, bid):
        user_row = fetch_one(conn, "SELECT * FROM user WHERE StudentId = ?", (sid,))
        if user_row is None:
            return False, "Your account was not found.", None
        user = User.from_row(user_row)
        book_row = fetch_one(conn, "SELECT * FROM book WHERE BookId = ?", (bid,))
        if book_row is None:
            return False, f"Book {bid} was not found.", None
        book = Book.from_row(book_row)

        existing = fetch_one(conn, "SELECT * FROM user_book WHERE StudentId = ? AND BookId = ?", (sid, bid))
        if existing and existing["BorrowState"]:
            return False, (f"You have already borrowed '{book.bookName}'. "
                           "The same book cannot be borrowed twice."), None

        active = fetch_one(conn, "SELECT COUNT(*) AS c FROM user_book WHERE StudentId = ? AND BorrowState = 1",
                           (sid,))["c"]
        limit = settings.BORROW_LIMIT_ADMIN if user.isAdmin else settings.BORROW_LIMIT_USER
        if active >= limit:
            kind = "administrators" if user.isAdmin else "regular users"
            return False, (f"Borrowing limit reached: {kind} may hold up to {limit} books "
                           f"at a time (currently {active})."), None

        holds_reservation = bool(existing) and (existing["BookingState"] or 0) > 0
        position = 0
        if holds_reservation:
            position = existing["BookingState"]
            if position > book.numCanBorrow:
                return False, (f"Your reservation is #{position} in the queue, but only "
                               f"{book.numCanBorrow} copy(ies) are available. Please wait."), None
        else:
            if book.numCanBorrow <= 0:
                return False, (f"Insufficient stock: '{book.bookName}' is out of stock. "
                               "You can reserve it instead."), None
            if book.numCanBorrow <= book.numBookinged:
                return False, ("Insufficient stock: the remaining copies are reserved for queued "
                               "users. You can reserve it instead."), None

        today = _today_str()
        if holds_reservation:
            conn.execute("UPDATE user_book SET BookingState = BookingState - 1 "
                         "WHERE BookId = ? AND BookingState > ?", (bid, position))
            conn.execute("UPDATE book SET NumCanBorrow = NumCanBorrow - 1, "
                         "NumBookinged = NumBookinged - 1 WHERE BookId = ?", (bid,))
        else:
            conn.execute("UPDATE book SET NumCanBorrow = NumCanBorrow - 1 WHERE BookId = ?", (bid,))

        if existing:
            conn.execute("UPDATE user_book SET BorrowTime = ?, ReturnTime = NULL, BorrowState = 1, "
                         "BookingState = 0 WHERE StudentId = ? AND BookId = ?", (today, sid, bid))
        else:
            conn.execute("INSERT INTO user_book (StudentId, BookId, BorrowTime, ReturnTime, BorrowState, "
                         "BookingState) VALUES (?, ?, ?, NULL, 1, 0)", (sid, bid, today))

        due = (date.today() + timedelta(days=settings.LOAN_PERIOD_DAYS)).isoformat()
        return True, f"Borrowed '{book.bookName}' (ID: {bid}). Due date: {due}.", None

    # ----- returning --------------------------------------------------------
    def return_book(self, student_id, book_id):
        """Return a borrowed book. Administrators may return on behalf of users."""
        sid = (student_id or "").strip()
        err = self._check_access(sid, allow_admin=True)
        if err:
            return False, err
        err, bid = self._validate_ids(sid, book_id)
        if err:
            return False, err
        ok, msg, head = self._execute(sid, bid, self._return_tx)
        if ok:
            log_operation("RETURN", auth_service.actor_id(), f"student_id={sid} book_id={bid}")
            if head:
                log_operation("NOTIFY", head["studentId"], f"book_id={bid} ready for reservation queue")
        return ok, msg

    def _return_tx(self, conn, sid, bid):
        row = fetch_one(conn, "SELECT * FROM user_book WHERE StudentId = ? AND BookId = ? AND BorrowState = 1",
                        (sid, bid))
        if row is None:
            return False, "No active loan of this book was found for this student.", None
        book_row = fetch_one(conn, "SELECT * FROM book WHERE BookId = ?", (bid,))
        if book_row is None:
            return False, f"Book {bid} was not found.", None
        today = _today_str()
        conn.execute("UPDATE user_book SET BorrowState = 0, ReturnTime = ?, BookingState = 0 "
                     "WHERE StudentId = ? AND BookId = ?", (today, sid, bid))
        conn.execute("UPDATE book SET NumCanBorrow = NumCanBorrow + 1 WHERE BookId = ?", (bid,))
        book = Book.from_row(book_row)
        msg = f"Returned '{book.bookName}' (ID: {bid}) on {today}. Stock updated."
        head = None
        if book.numBookinged > 0:
            head_row = fetch_one(
                conn,
                "SELECT ub.StudentId, u.Name FROM user_book ub JOIN user u ON u.StudentId = ub.StudentId "
                "WHERE ub.BookId = ? AND ub.BookingState = 1",
                (bid,),
            )
            if head_row is not None:
                head = {"studentId": head_row["StudentId"], "name": head_row["Name"]}
                msg += f" Next in queue: {head['name']} ({head['studentId']}) has been notified."
        return True, msg, head

    # ----- reservations -----------------------------------------------------
    def reserve_book(self, student_id, book_id):
        """Join the reservation queue for an out-of-stock book. Returns (success, message)."""
        sid = (student_id or "").strip()
        err = self._check_access(sid)
        if err:
            return False, err
        err, bid = self._validate_ids(sid, book_id)
        if err:
            return False, err
        ok, msg, _ = self._execute(sid, bid, self._reserve_tx)
        if ok:
            log_operation("RESERVE", sid, f"book_id={bid}")
        return ok, msg

    def _reserve_tx(self, conn, sid, bid):
        if fetch_one(conn, "SELECT StudentId FROM user WHERE StudentId = ?", (sid,)) is None:
            return False, "Your account was not found.", None
        book_row = fetch_one(conn, "SELECT * FROM book WHERE BookId = ?", (bid,))
        if book_row is None:
            return False, f"Book {bid} was not found.", None
        book = Book.from_row(book_row)
        existing = fetch_one(conn, "SELECT * FROM user_book WHERE StudentId = ? AND BookId = ?", (sid, bid))
        if existing and existing["BorrowState"]:
            return False, "You are currently borrowing this book; you cannot reserve it.", None
        if existing and (existing["BookingState"] or 0) > 0:
            return False, (f"You are already in the reservation queue for this book "
                           f"(queue number {existing['BookingState']})."), None
        if book.numCanBorrow > book.numBookinged:
            return False, "Copies are available now. Please borrow the book directly instead.", None
        if book.numBookinged >= book.numStorage:
            return False, (f"The reservation queue is full (maximum {book.numStorage}, equal to the "
                           "stock quantity). Please try again later."), None
        position = book.numBookinged + 1
        today = _today_str()
        if existing:
            conn.execute("UPDATE user_book SET BorrowTime = ?, ReturnTime = NULL, BorrowState = 0, "
                         "BookingState = ? WHERE StudentId = ? AND BookId = ?",
                         (today, position, sid, bid))
        else:
            conn.execute("INSERT INTO user_book (StudentId, BookId, BorrowTime, ReturnTime, BorrowState, "
                         "BookingState) VALUES (?, ?, ?, NULL, 0, ?)", (sid, bid, today, position))
        conn.execute("UPDATE book SET NumBookinged = NumBookinged + 1 WHERE BookId = ?", (bid,))
        return True, (f"Reservation successful for '{book.bookName}'. "
                      f"Your queue number is {position}."), None

    def cancel_reservation(self, student_id, book_id):
        sid = (student_id or "").strip()
        err = self._check_access(sid, allow_admin=True)
        if err:
            return False, err
        err, bid = self._validate_ids(sid, book_id)
        if err:
            return False, err
        ok, msg, _ = self._execute(sid, bid, self._cancel_tx)
        if ok:
            log_operation("CANCEL_RESERVATION", auth_service.actor_id(), f"student_id={sid} book_id={bid}")
        return ok, msg

    def _cancel_tx(self, conn, sid, bid):
        row = fetch_one(conn, "SELECT * FROM user_book WHERE StudentId = ? AND BookId = ? "
                              "AND BorrowState = 0 AND BookingState > 0", (sid, bid))
        if row is None:
            return False, "No reservation was found for this book.", None
        position = row["BookingState"]
        conn.execute("UPDATE user_book SET BookingState = BookingState - 1 "
                     "WHERE BookId = ? AND BookingState > ?", (bid, position))
        if row["ReturnTime"] is None:
            conn.execute("DELETE FROM user_book WHERE StudentId = ? AND BookId = ?", (sid, bid))
        else:
            conn.execute("UPDATE user_book SET BookingState = 0 WHERE StudentId = ? AND BookId = ?", (sid, bid))
        conn.execute("UPDATE book SET NumBookinged = NumBookinged - 1 WHERE BookId = ?", (bid,))
        return True, "Your reservation has been cancelled.", None

    # ----- queries ----------------------------------------------------------
    def get_user_history(self, student_id):
        """Return {'borrowing': [...], 'reserved': [...], 'returned': [...]}."""
        result = {"borrowing": [], "reserved": [], "returned": []}
        try:
            rows = db_manager.execute_query(
                "SELECT ub.BookId, ub.BorrowTime, ub.ReturnTime, ub.BorrowState, ub.BookingState, "
                "b.BookName, b.Auth FROM user_book ub JOIN book b ON b.BookId = ub.BookId "
                "WHERE ub.StudentId = ? ORDER BY ub.BorrowTime DESC, ub.BookId",
                (student_id,),
            )
        except DatabaseError:
            return result
        for r in rows:
            item = {
                "book_id": r["BookId"],
                "book_name": r["BookName"],
                "author": r["Auth"],
                "borrow_time": r["BorrowTime"],
                "return_time": r["ReturnTime"] or "-",
                "due_date": "-",
                "status": "",
            }
            if r["BorrowState"]:
                item["due_date"], item["status"] = _loan_info(r["BorrowTime"])
                result["borrowing"].append(item)
            elif (r["BookingState"] or 0) > 0:
                item["status"] = f"Reserved (queue #{r['BookingState']})"
                result["reserved"].append(item)
            elif r["ReturnTime"]:
                item["status"] = "Returned"
                result["returned"].append(item)
        return result

    def get_ready_reservations(self, student_id):
        """Titles of reserved books whose queue position is now within available stock."""
        try:
            rows = db_manager.execute_query(
                "SELECT b.BookName FROM user_book ub JOIN book b ON b.BookId = ub.BookId "
                "WHERE ub.StudentId = ? AND ub.BorrowState = 0 AND ub.BookingState > 0 "
                "AND ub.BookingState <= b.NumCanBorrow",
                (student_id,),
            )
        except DatabaseError:
            return []
        return [r["BookName"] for r in rows]

    def _loan_rows(self, sql, params=()):
        try:
            rows = db_manager.execute_query(sql, params)
        except DatabaseError:
            return []
        result = []
        for r in rows:
            due, status = _loan_info(r["BorrowTime"])
            result.append({
                "student_id": r["StudentId"],
                "name": r["Name"],
                "book_id": r["BookId"],
                "book_name": r["BookName"],
                "borrow_time": r["BorrowTime"],
                "due_date": due,
                "status": status,
            })
        return result

    def get_active_loans(self):
        return self._loan_rows(
            "SELECT ub.StudentId, ub.BookId, ub.BorrowTime, u.Name, b.BookName FROM user_book ub "
            "JOIN user u ON u.StudentId = ub.StudentId JOIN book b ON b.BookId = ub.BookId "
            "WHERE ub.BorrowState = 1 ORDER BY ub.BorrowTime, ub.StudentId"
        )

    def get_overdue_loans(self):
        return [row for row in self.get_active_loans() if row["status"] == "OVERDUE"]

    def get_reservation_queues(self):
        try:
            rows = db_manager.execute_query(
                "SELECT ub.StudentId, ub.BookId, ub.BookingState, u.Name, b.BookName FROM user_book ub "
                "JOIN user u ON u.StudentId = ub.StudentId JOIN book b ON b.BookId = ub.BookId "
                "WHERE ub.BookingState > 0 ORDER BY ub.BookId, ub.BookingState"
            )
        except DatabaseError:
            return []
        return [{
            "queue": r["BookingState"],
            "book_id": r["BookId"],
            "book_name": r["BookName"],
            "student_id": r["StudentId"],
            "name": r["Name"],
        } for r in rows]


borrow_service = BorrowService()
