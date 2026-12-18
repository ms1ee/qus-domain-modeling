"""Borrowing, returning and reservation workflows. Each change runs in a transaction."""
import datetime as dt

from config.settings import BORROW_LIMIT_ADMIN, BORROW_LIMIT_USER, LOAN_PERIOD_DAYS, MAX_COPIES_PER_USER
from services.auth_service import auth_service
from utils.database import db_manager
from utils.errors import BusinessError, DatabaseError
from utils.logger import log_error, log_operation, log_system_event
from utils.validators import clean_text, validator

DUE_DATE_SQL = f"date(ub.BorrowTime, '+{LOAN_PERIOD_DAYS} days')"


def _today():
    return dt.date.today()


class BorrowService:
    @staticmethod
    def _validate_ids(student_id, book_id):
        for ok, err in (validator.validate_student_id(student_id), validator.validate_book_id(book_id)):
            if not ok:
                return err
        return None

    @staticmethod
    def _pending_queue(tx, book_id):
        """Pending reservations for a book, ordered by queue position."""
        return tx.query(
            "SELECT StudentId, BookingState FROM user_book "
            "WHERE BookId = ? AND BorrowState = 0 AND BookingState > 0 ORDER BY BookingState, LoanId",
            (book_id,),
        )

    @staticmethod
    def _remove_reservation(tx, student_id, book_id):
        """Delete a pending reservation, shift later queue positions and update the counter."""
        rows = tx.query(
            "SELECT BookingState FROM user_book WHERE StudentId = ? AND BookId = ? "
            "AND BorrowState = 0 AND BookingState > 0",
            (student_id, book_id),
        )
        if not rows:
            return False
        position = rows[0]["BookingState"]
        tx.update(
            "DELETE FROM user_book WHERE StudentId = ? AND BookId = ? AND BorrowState = 0 AND BookingState > 0",
            (student_id, book_id),
        )
        tx.update(
            "UPDATE user_book SET BookingState = BookingState - 1, UpdateTime = CURRENT_TIMESTAMP "
            "WHERE BookId = ? AND BorrowState = 0 AND BookingState > ?",
            (book_id, position),
        )
        tx.update(
            "UPDATE book SET NumBookinged = NumBookinged - 1, UpdateTime = CURRENT_TIMESTAMP "
            "WHERE BookId = ? AND NumBookinged > 0",
            (book_id,),
        )
        return True

    def borrow_book(self, student_id, book_id):
        """Borrow one copy of a book. Returns (success, message)."""
        sid = clean_text(student_id)
        bid = clean_text(book_id)
        error = self._validate_ids(sid, bid)
        if error:
            return False, error
        today = _today().isoformat()
        try:
            with db_manager.transaction() as tx:
                users = tx.query("SELECT StudentId, IsAdmin FROM user WHERE StudentId = ?", (sid,))
                if not users:
                    raise BusinessError(f"Student ID '{sid}' is not registered.")
                books = tx.query("SELECT * FROM book WHERE BookId = ?", (bid,))
                if not books:
                    raise BusinessError(f"Book ID '{bid}' does not exist.")
                book = books[0]
                title = book["BookName"]
                limit = BORROW_LIMIT_ADMIN if users[0]["IsAdmin"] else BORROW_LIMIT_USER
                active = tx.query("SELECT BookId FROM user_book WHERE StudentId = ? AND BorrowState = 1", (sid,))
                if len(active) >= limit:
                    raise BusinessError(f"Borrowing limit reached: at most {limit} books can be borrowed at a time.")
                copies = sum(1 for row in active if row["BookId"] == bid)
                if copies >= MAX_COPIES_PER_USER:
                    raise BusinessError(
                        f"You have already borrowed '{title}' ({copies} copies). "
                        "You cannot borrow more copies of this book.")
                if book["NumCanBorrow"] <= 0:
                    raise BusinessError(f"Insufficient stock: '{title}' has no copies available. You can reserve it instead.")
                queue = self._pending_queue(tx, bid)
                has_reservation = any(entry["StudentId"] == sid for entry in queue)
                if queue:
                    if has_reservation:
                        if queue[0]["StudentId"] != sid:
                            raise BusinessError("Earlier users in the reservation queue have priority for this book.")
                        self._remove_reservation(tx, sid, bid)
                    elif book["NumCanBorrow"] <= len(queue):
                        raise BusinessError("The remaining copies are reserved for users in the queue.")
                tx.update(
                    "INSERT INTO user_book (StudentId, BookId, BorrowTime, ReturnTime, BorrowState, BookingState) "
                    "VALUES (?, ?, ?, NULL, 1, 0)",
                    (sid, bid, today),
                )
                changed = tx.update(
                    "UPDATE book SET NumCanBorrow = NumCanBorrow - 1, UpdateTime = CURRENT_TIMESTAMP "
                    "WHERE BookId = ? AND NumCanBorrow > 0",
                    (bid,),
                )
                if changed != 1:
                    raise BusinessError("Insufficient stock: the book is no longer available.")
        except BusinessError as exc:
            log_operation("BORROW_REJECTED", sid, f"book {bid}: {exc}")
            return False, str(exc)
        except DatabaseError as exc:
            return False, str(exc)
        due = _today() + dt.timedelta(days=LOAN_PERIOD_DAYS)
        log_operation("BORROW", sid, f"borrowed book {bid}")
        return True, f"Book '{title}' borrowed successfully. Borrow date: {today}. Due date: {due.isoformat()}."

    def return_book(self, student_id, book_id):
        """Return one borrowed copy. Returns (success, message)."""
        sid = clean_text(student_id)
        bid = clean_text(book_id)
        error = self._validate_ids(sid, bid)
        if error:
            return False, error
        try:
            with db_manager.transaction() as tx:
                loans = tx.query(
                    "SELECT LoanId, BorrowTime FROM user_book WHERE StudentId = ? AND BookId = ? "
                    "AND BorrowState = 1 ORDER BY BorrowTime, LoanId",
                    (sid, bid),
                )
                if not loans:
                    raise BusinessError("No active loan of this book was found for the given student ID.")
                books = tx.query("SELECT BookName FROM book WHERE BookId = ?", (bid,))
                if not books:
                    raise BusinessError("Book ID does not exist.")
                title = books[0]["BookName"]
                today = _today()
                tx.update(
                    "UPDATE user_book SET BorrowState = 0, ReturnTime = ?, UpdateTime = CURRENT_TIMESTAMP "
                    "WHERE LoanId = ?",
                    (today.isoformat(), loans[0]["LoanId"]),
                )
                changed = tx.update(
                    "UPDATE book SET NumCanBorrow = NumCanBorrow + 1, UpdateTime = CURRENT_TIMESTAMP "
                    "WHERE BookId = ? AND NumCanBorrow < NumStorage",
                    (bid,),
                )
                if changed != 1:
                    raise BusinessError("Inventory inconsistency detected; the return could not be recorded.")
                queue = self._pending_queue(tx, bid)
                borrow_date = dt.date.fromisoformat(str(loans[0]["BorrowTime"])[:10])
        except BusinessError as exc:
            return False, str(exc)
        except DatabaseError as exc:
            return False, str(exc)
        overdue = today > borrow_date + dt.timedelta(days=LOAN_PERIOD_DAYS)
        message = f"Book '{title}' returned successfully. Return date: {today.isoformat()}."
        if overdue:
            message += " Note: the book was returned after its due date."
        if queue:
            first = queue[0]["StudentId"]
            log_system_event("RESERVATION_NOTICE",
                             f"book {bid} returned; queue position 1 notified: student {first}")
            message += f" Queue notice: student {first} is first in line and has been notified."
        log_operation("RETURN", sid, f"returned book {bid}")
        return True, message

    def reserve_book(self, student_id, book_id):
        """Join the reservation queue for a book that is out of stock. Returns (success, message)."""
        sid = clean_text(student_id)
        bid = clean_text(book_id)
        error = self._validate_ids(sid, bid)
        if error:
            return False, error
        today = _today().isoformat()
        try:
            with db_manager.transaction() as tx:
                users = tx.query("SELECT StudentId FROM user WHERE StudentId = ?", (sid,))
                if not users:
                    raise BusinessError(f"Student ID '{sid}' is not registered.")
                books = tx.query("SELECT * FROM book WHERE BookId = ?", (bid,))
                if not books:
                    raise BusinessError(f"Book ID '{bid}' does not exist.")
                book = books[0]
                if book["NumCanBorrow"] > 0:
                    raise BusinessError("The book is currently available. Please borrow it directly instead of reserving.")
                existing = [entry for entry in self._pending_queue(tx, bid) if entry["StudentId"] == sid]
                if existing:
                    raise BusinessError("You are already in the reservation queue for this book.")
                if book["NumBookinged"] >= book["NumStorage"]:
                    raise BusinessError("The reservation queue for this book is full.")
                position = len(self._pending_queue(tx, bid)) + 1
                tx.update(
                    "INSERT INTO user_book (StudentId, BookId, BorrowTime, ReturnTime, BorrowState, BookingState) "
                    "VALUES (?, ?, ?, NULL, 0, ?)",
                    (sid, bid, today, position),
                )
                tx.update(
                    "UPDATE book SET NumBookinged = NumBookinged + 1, UpdateTime = CURRENT_TIMESTAMP WHERE BookId = ?",
                    (bid,),
                )
        except (BusinessError, DatabaseError) as exc:
            return False, str(exc)
        log_operation("RESERVE", sid, f"reserved book {bid} at queue position {position}")
        return True, f"Reservation successful for '{books[0]['BookName']}'. Your queue number is {position}."

    def cancel_reservation(self, student_id, book_id):
        sid = clean_text(student_id)
        bid = clean_text(book_id)
        error = self._validate_ids(sid, bid)
        if error:
            return False, error
        try:
            with db_manager.transaction() as tx:
                if not self._remove_reservation(tx, sid, bid):
                    raise BusinessError("No pending reservation was found for this student and book.")
        except (BusinessError, DatabaseError) as exc:
            return False, str(exc)
        log_operation("RESERVE_CANCEL", sid, f"cancelled reservation for book {bid}")
        return True, "Reservation cancelled. Remaining queue positions have been updated."

    def get_user_history(self, student_id):
        """Return {'current', 'reservations', 'past'} circulation records for a user."""
        sid = clean_text(student_id)
        rows = db_manager.execute_query(
            "SELECT ub.LoanId, ub.BookId, b.BookName, ub.BorrowTime, ub.ReturnTime, "
            "ub.BorrowState, ub.BookingState, "
            f"{DUE_DATE_SQL} AS DueDate "
            "FROM user_book ub LEFT JOIN book b ON b.BookId = ub.BookId "
            "WHERE ub.StudentId = ? ORDER BY ub.BorrowTime DESC, ub.LoanId DESC",
            (sid,),
        )
        today = _today().isoformat()
        current, reservations, past = [], [], []
        for row in rows:
            if row["BorrowState"]:
                row["Overdue"] = "Yes" if today > str(row["DueDate"]) else "No"
                current.append(row)
            elif row["BookingState"]:
                reservations.append(row)
            else:
                past.append(row)
        return {"current": current, "reservations": reservations, "past": past}

    def list_active_loans(self):
        return db_manager.execute_query(
            "SELECT ub.StudentId, u.Name, ub.BookId, b.BookName, ub.BorrowTime, "
            f"{DUE_DATE_SQL} AS DueDate "
            "FROM user_book ub LEFT JOIN user u ON u.StudentId = ub.StudentId "
            "LEFT JOIN book b ON b.BookId = ub.BookId "
            "WHERE ub.BorrowState = 1 ORDER BY DueDate, ub.StudentId"
        )


borrow_service = BorrowService()
