"""Circulation: borrowing, returning, reservations and personal circulation records."""
from datetime import date, datetime, timedelta

from config.settings import LOAN_PERIOD_DAYS, MAX_BORROW_ADMIN, MAX_BORROW_USER
from models.entities import Book
from services.auth_service import auth_service
from utils.database import DB_ERRORS, db_manager, execute, fetch
from utils.logger import log_error, log_operation
from utils.validators import to_text, validator


def _today():
    return date.today().isoformat()


def _due_date(borrow_time_text):
    borrowed = datetime.strptime(borrow_time_text, "%Y-%m-%d").date()
    return (borrowed + timedelta(days=LOAN_PERIOD_DAYS)).isoformat()


def _is_overdue(borrow_time_text):
    borrowed = datetime.strptime(borrow_time_text, "%Y-%m-%d").date()
    return date.today() > borrowed + timedelta(days=LOAN_PERIOD_DAYS)


def _escape_like(text):
    return text.replace("\\", "\\\\").replace("%", "\\%").replace("_", "\\_")


class BorrowService:
    @staticmethod
    def _require_login(student_id, allow_admin=False):
        """Return (ok, message, student_id). Users may only act on their own account unless allow_admin."""
        user = auth_service.current_user
        if user is None:
            return False, "Authentication required. Please log in first.", None
        sid = to_text(student_id) or user.student_id
        ok, msg = validator.validate_student_id(sid)
        if not ok:
            return False, msg, None
        if sid != user.student_id and not (allow_admin and user.is_admin_user):
            return False, "You can only perform this operation on your own account.", None
        return True, "", sid

    @staticmethod
    def _renumber_queue(conn, book_id):
        rows = fetch(
            conn,
            "SELECT StudentId FROM user_book WHERE BookId = ? AND BookingState > 0 ORDER BY BookingState",
            (book_id,),
        )
        for index, row in enumerate(rows, start=1):
            execute(
                conn,
                "UPDATE user_book SET BookingState = ? WHERE StudentId = ? AND BookId = ?",
                (index, row["StudentId"], book_id),
            )

    def borrow_book(self, student_id, book_id):
        ok, msg, sid = self._require_login(student_id)
        if not ok:
            return False, msg
        bid = to_text(book_id)
        ok, msg = validator.validate_book_id(bid)
        if not ok:
            return False, msg
        user = auth_service.current_user
        limit = MAX_BORROW_ADMIN if user.is_admin_user else MAX_BORROW_USER

        def _tx(conn):
            books = fetch(conn, "SELECT * FROM book WHERE BookId = ?", (bid,))
            if not books:
                return False, f"Book '{bid}' was not found."
            book = books[0]
            title = book["BookName"]
            existing = fetch(conn, "SELECT * FROM user_book WHERE StudentId = ? AND BookId = ?", (sid, bid))
            if existing and existing[0]["BorrowState"] == 1:
                return False, f"You have already borrowed '{title}'. A user cannot borrow the same book twice."
            if book["NumCanBorrow"] <= 0:
                return False, f"Insufficient stock: '{title}' has no copies available. You can reserve it instead."
            active = fetch(
                conn,
                "SELECT COUNT(*) AS c FROM user_book WHERE StudentId = ? AND BorrowState = 1",
                (sid,),
            )[0]["c"]
            if active >= limit:
                return False, f"Borrowing limit reached: at most {limit} books can be borrowed at a time. Return a book first."
            today = _today()
            held_reservation = bool(existing) and existing[0]["BookingState"] > 0
            if existing:
                execute(
                    conn,
                    "UPDATE user_book SET BorrowTime = ?, ReturnTime = NULL, BorrowState = 1, BookingState = 0, "
                    "UpdateTime = CURRENT_TIMESTAMP WHERE StudentId = ? AND BookId = ?",
                    (today, sid, bid),
                )
            else:
                execute(
                    conn,
                    "INSERT INTO user_book (StudentId, BookId, BorrowTime, ReturnTime, BorrowState, BookingState) "
                    "VALUES (?, ?, ?, NULL, 1, 0)",
                    (sid, bid, today),
                )
            execute(
                conn,
                "UPDATE book SET NumCanBorrow = NumCanBorrow - 1, UpdateTime = CURRENT_TIMESTAMP WHERE BookId = ?",
                (bid,),
            )
            if held_reservation:
                execute(conn, "UPDATE book SET NumBookinged = NumBookinged - 1 WHERE BookId = ?", (bid,))
                self._renumber_queue(conn, bid)
            remaining = book["NumCanBorrow"] - 1
            return True, (
                f"Borrowed '{title}' successfully. Borrow date: {today}, due date: {_due_date(today)}. "
                f"Remaining available copies: {remaining}."
            )

        try:
            ok, msg = db_manager.run_transaction(_tx)
        except DB_ERRORS as exc:
            log_error("borrow_book", str(exc))
            return False, "Borrowing failed due to a database error. Please try again."
        if ok:
            log_operation("borrow_book", sid, f"Borrowed book '{bid}'")
        return ok, msg

    def return_book(self, student_id, book_id):
        ok, msg, sid = self._require_login(student_id, allow_admin=True)
        if not ok:
            return False, msg
        bid = to_text(book_id)
        ok, msg = validator.validate_book_id(bid)
        if not ok:
            return False, msg

        def _tx(conn):
            rows = fetch(conn, "SELECT * FROM user_book WHERE StudentId = ? AND BookId = ?", (sid, bid))
            if not rows or rows[0]["BorrowState"] != 1:
                return False, "No active loan of this book was found for the given student ID."
            today = _today()
            if rows[0]["BorrowTime"] and today < rows[0]["BorrowTime"]:
                return False, "Return date cannot be earlier than the borrow date."
            execute(
                conn,
                "UPDATE user_book SET BorrowState = 0, ReturnTime = ?, UpdateTime = CURRENT_TIMESTAMP "
                "WHERE StudentId = ? AND BookId = ?",
                (today, sid, bid),
            )
            execute(
                conn,
                "UPDATE book SET NumCanBorrow = MIN(NumCanBorrow + 1, NumStorage), UpdateTime = CURRENT_TIMESTAMP "
                "WHERE BookId = ?",
                (bid,),
            )
            title_rows = fetch(conn, "SELECT BookName FROM book WHERE BookId = ?", (bid,))
            title = title_rows[0]["BookName"] if title_rows else bid
            queue = fetch(
                conn,
                "SELECT StudentId FROM user_book WHERE BookId = ? AND BookingState > 0 ORDER BY BookingState LIMIT 1",
                (bid,),
            )
            message = f"Returned '{title}' successfully. Return date: {today}."
            if queue:
                next_student = queue[0]["StudentId"]
                message += f" Notification: reader {next_student} is first in the reservation queue and can now borrow it."
                log_operation("reservation_notify", next_student, f"Book '{bid}' is available for the reservation queue")
            return True, message

        try:
            ok, msg = db_manager.run_transaction(_tx)
        except DB_ERRORS as exc:
            log_error("return_book", str(exc))
            return False, "Return failed due to a database error. Please try again."
        if ok:
            log_operation("return_book", auth_service.current_user_id, f"Returned book '{bid}' for '{sid}'")
        return ok, msg

    def reserve_book(self, student_id, book_id):
        ok, msg, sid = self._require_login(student_id)
        if not ok:
            return False, msg
        bid = to_text(book_id)
        ok, msg = validator.validate_book_id(bid)
        if not ok:
            return False, msg

        def _tx(conn):
            books = fetch(conn, "SELECT * FROM book WHERE BookId = ?", (bid,))
            if not books:
                return False, f"Book '{bid}' was not found."
            book = books[0]
            title = book["BookName"]
            existing = fetch(conn, "SELECT * FROM user_book WHERE StudentId = ? AND BookId = ?", (sid, bid))
            if existing and existing[0]["BorrowState"] == 1:
                return False, f"You are currently borrowing '{title}'; no reservation is needed."
            if existing and existing[0]["BookingState"] > 0:
                return False, f"You are already in the reservation queue for '{title}' (queue number {existing[0]['BookingState']})."
            if book["NumCanBorrow"] > 0:
                return False, f"'{title}' is currently available. Please borrow it directly instead of reserving."
            if book["NumBookinged"] >= book["NumStorage"]:
                return False, (
                    f"The reservation queue for '{title}' is full "
                    f"(reservations are limited to the stock quantity: {book['NumStorage']})."
                )
            position = fetch(
                conn,
                "SELECT COALESCE(MAX(BookingState), 0) + 1 AS p FROM user_book WHERE BookId = ?",
                (bid,),
            )[0]["p"]
            today = _today()
            if existing:
                execute(
                    conn,
                    "UPDATE user_book SET BookingState = ?, BorrowTime = ?, ReturnTime = NULL, BorrowState = 0, "
                    "UpdateTime = CURRENT_TIMESTAMP WHERE StudentId = ? AND BookId = ?",
                    (position, today, sid, bid),
                )
            else:
                execute(
                    conn,
                    "INSERT INTO user_book (StudentId, BookId, BorrowTime, ReturnTime, BorrowState, BookingState) "
                    "VALUES (?, ?, ?, NULL, 0, ?)",
                    (sid, bid, today, position),
                )
            execute(
                conn,
                "UPDATE book SET NumBookinged = NumBookinged + 1, UpdateTime = CURRENT_TIMESTAMP WHERE BookId = ?",
                (bid,),
            )
            return True, f"Reservation successful for '{title}'. Your queue number is {position}."

        try:
            ok, msg = db_manager.run_transaction(_tx)
        except DB_ERRORS as exc:
            log_error("reserve_book", str(exc))
            return False, "Reservation failed due to a database error. Please try again."
        if ok:
            log_operation("reserve_book", sid, f"Reserved book '{bid}'")
        return ok, msg

    def cancel_reservation(self, student_id, book_id):
        ok, msg, sid = self._require_login(student_id, allow_admin=True)
        if not ok:
            return False, msg
        bid = to_text(book_id)

        def _tx(conn):
            rows = fetch(conn, "SELECT * FROM user_book WHERE StudentId = ? AND BookId = ?", (sid, bid))
            if not rows or rows[0]["BookingState"] <= 0:
                return False, "No active reservation was found for this book."
            execute(
                conn,
                "UPDATE user_book SET BookingState = 0, UpdateTime = CURRENT_TIMESTAMP WHERE StudentId = ? AND BookId = ?",
                (sid, bid),
            )
            execute(
                conn,
                "UPDATE book SET NumBookinged = MAX(NumBookinged - 1, 0), UpdateTime = CURRENT_TIMESTAMP WHERE BookId = ?",
                (bid,),
            )
            self._renumber_queue(conn, bid)
            return True, "Reservation cancelled successfully."

        try:
            ok, msg = db_manager.run_transaction(_tx)
        except DB_ERRORS as exc:
            log_error("cancel_reservation", str(exc))
            return False, "Cancellation failed due to a database error."
        if ok:
            log_operation("cancel_reservation", sid, f"Cancelled reservation for book '{bid}'")
        return ok, msg

    def get_user_records(self, student_id):
        """Return {'borrowed': [...], 'reservations': [...], 'history': [...]} for a user."""
        sid = to_text(student_id)
        rows = db_manager.execute_query(
            "SELECT ub.*, b.BookName AS BookName FROM user_book ub JOIN book b ON b.BookId = ub.BookId "
            "WHERE ub.StudentId = ? ORDER BY ub.BorrowTime DESC, ub.BookId",
            (sid,),
        )
        result = {"borrowed": [], "reservations": [], "history": []}
        for row in rows:
            item = {
                "book_id": row["BookId"],
                "title": row["BookName"],
                "borrow_time": row["BorrowTime"],
                "return_time": row["ReturnTime"],
                "due_date": _due_date(row["BorrowTime"]),
                "overdue": False,
                "queue_number": row["BookingState"],
            }
            if row["BorrowState"] == 1:
                item["overdue"] = _is_overdue(row["BorrowTime"])
                result["borrowed"].append(item)
            elif row["BookingState"] > 0:
                result["reservations"].append(item)
            else:
                result["history"].append(item)
        return result

    def get_book_status(self, book_id):
        """Return {'book': Book, 'borrowers': [...], 'queue': [...]} or None if the book does not exist."""
        bid = to_text(book_id)
        rows = db_manager.execute_query("SELECT * FROM book WHERE BookId = ?", (bid,))
        if not rows:
            return None
        book = Book.from_row(rows[0])
        borrowers = db_manager.execute_query(
            "SELECT ub.StudentId AS student_id, u.Name AS name, ub.BorrowTime AS borrow_time "
            "FROM user_book ub JOIN user u ON u.StudentId = ub.StudentId "
            "WHERE ub.BookId = ? AND ub.BorrowState = 1 ORDER BY ub.BorrowTime",
            (bid,),
        )
        for item in borrowers:
            item["due_date"] = _due_date(item["borrow_time"])
            item["overdue"] = _is_overdue(item["borrow_time"])
        queue = db_manager.execute_query(
            "SELECT ub.StudentId AS student_id, u.Name AS name, ub.BookingState AS queue_number "
            "FROM user_book ub JOIN user u ON u.StudentId = ub.StudentId "
            "WHERE ub.BookId = ? AND ub.BookingState > 0 ORDER BY ub.BookingState",
            (bid,),
        )
        return {"book": book, "borrowers": borrowers, "queue": queue}

    def get_active_loans(self):
        rows = db_manager.execute_query(
            "SELECT ub.StudentId AS student_id, u.Name AS name, ub.BookId AS book_id, "
            "b.BookName AS title, ub.BorrowTime AS borrow_time FROM user_book ub "
            "JOIN user u ON u.StudentId = ub.StudentId JOIN book b ON b.BookId = ub.BookId "
            "WHERE ub.BorrowState = 1 ORDER BY ub.BorrowTime, ub.StudentId"
        )
        for item in rows:
            item["due_date"] = _due_date(item["borrow_time"])
            item["overdue"] = _is_overdue(item["borrow_time"])
        return rows

    def get_reservations(self):
        return db_manager.execute_query(
            "SELECT ub.BookId AS book_id, b.BookName AS title, ub.StudentId AS student_id, "
            "u.Name AS name, ub.BookingState AS queue_number FROM user_book ub "
            "JOIN user u ON u.StudentId = ub.StudentId JOIN book b ON b.BookId = ub.BookId "
            "WHERE ub.BookingState > 0 ORDER BY ub.BookId, ub.BookingState"
        )


borrow_service = BorrowService()
