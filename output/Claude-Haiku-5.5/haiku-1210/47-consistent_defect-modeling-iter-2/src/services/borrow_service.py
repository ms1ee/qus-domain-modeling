"""Circulation service: borrowing, returning and reserving books."""
from datetime import date

from config.settings import LOAN_PERIOD_DAYS, MAX_BORROW_ADMIN, MAX_BORROW_REGULAR, MAX_COPIES_PER_USER
from models.loan import Loan
from services.auth_service import current_operator_id
from utils.database import DatabaseError, db_manager
from utils.logger import log_operation
from utils.validators import validator


def _today_text():
    return date.today().isoformat()


class BorrowService:
    """Implements borrowing, returning and reservation queue rules (all in transactions)."""

    @staticmethod
    def borrow_limit_for(is_admin):
        return MAX_BORROW_ADMIN if is_admin else MAX_BORROW_REGULAR

    @staticmethod
    def _remove_reservation(tx, record_id, book_id, position):
        """Delete a reservation row and shift the queue positions behind it."""
        tx.update("DELETE FROM user_book WHERE RecordId = ?", (record_id,))
        tx.update("UPDATE book SET NumBookinged = NumBookinged - 1 "
                  "WHERE BookId = ? AND NumBookinged > 0", (book_id,))
        tx.update("UPDATE user_book SET BookingState = BookingState - 1 "
                  "WHERE BookId = ? AND BookingState > ?", (book_id, position))

    def borrow_book(self, student_id, book_id):
        """Borrow one copy of a book. Returns (success, message)."""
        valid, message = validator.validate_student_id(student_id)
        if not valid:
            return False, message
        valid, message = validator.validate_book_id(book_id)
        if not valid:
            return False, message
        try:
            with db_manager.transaction() as tx:
                users = tx.query("SELECT StudentId, IsAdmin FROM user WHERE StudentId = ?", (student_id,))
                if not users:
                    return False, f"Student ID '{student_id}' is not registered."
                is_admin = int(users[0]["IsAdmin"] or 0) == 1

                books = tx.query(
                    "SELECT BookName, NumCanBorrow, NumBookinged FROM book WHERE BookId = ?", (book_id,))
                if not books:
                    return False, f"Book ID '{book_id}' does not exist."
                name = books[0]["BookName"]
                available = int(books[0]["NumCanBorrow"] or 0)
                queued = int(books[0]["NumBookinged"] or 0)

                if available <= 0:
                    return False, (f"Insufficient stock: '{name}' has no copies available. "
                                   f"You can reserve it instead.")

                reservation = tx.query(
                    "SELECT RecordId, BookingState FROM user_book WHERE StudentId = ? AND BookId = ? "
                    "AND BorrowState = 0 AND BookingState > 0", (student_id, book_id))
                if reservation:
                    position = int(reservation[0]["BookingState"])
                    if available < position:
                        return False, (f"'{name}' is reserved for earlier users in the queue. "
                                       f"Your queue position is {position}.")
                elif available <= queued:
                    return False, (f"All available copies of '{name}' are reserved for users "
                                   f"in the queue.")

                copies = tx.query(
                    "SELECT COUNT(*) AS cnt FROM user_book WHERE StudentId = ? AND BookId = ? "
                    "AND BorrowState = 1", (student_id, book_id))
                if int(copies[0]["cnt"]) >= MAX_COPIES_PER_USER:
                    return False, (f"'{name}' has already been borrowed by the current user "
                                   f"(maximum {MAX_COPIES_PER_USER} copies).")

                total = tx.query(
                    "SELECT COUNT(*) AS cnt FROM user_book WHERE StudentId = ? AND BorrowState = 1",
                    (student_id,))
                limit = self.borrow_limit_for(is_admin)
                if int(total[0]["cnt"]) >= limit:
                    return False, f"Borrowing limit reached: at most {limit} books per user."

                borrowed_on = _today_text()
                tx.update(
                    "INSERT INTO user_book (StudentId, BookId, BorrowTime, ReturnTime, BorrowState, "
                    "BookingState) VALUES (?, ?, ?, NULL, 1, 0)",
                    (student_id, book_id, borrowed_on),
                )
                tx.update(
                    "UPDATE book SET NumCanBorrow = NumCanBorrow - 1, UpdateTime = CURRENT_TIMESTAMP "
                    "WHERE BookId = ?", (book_id,))
                if reservation:
                    self._remove_reservation(tx, reservation[0]["RecordId"], book_id,
                                             int(reservation[0]["BookingState"]))
        except DatabaseError as exc:
            return False, str(exc)

        due = date.fromisoformat(borrowed_on)
        due_text = (date.fromordinal(due.toordinal() + LOAN_PERIOD_DAYS)).isoformat()
        log_operation("BOOK_BORROW", current_operator_id(),
                      f"Student '{student_id}' borrowed '{book_id}'")
        return True, (f"Borrow successful: '{name}' (ID: {book_id}) borrowed on {borrowed_on}. "
                      f"Please return it by {due_text}.")

    def return_book(self, student_id, book_id):
        """Return one borrowed copy. Returns (success, message)."""
        valid, message = validator.validate_student_id(student_id)
        if not valid:
            return False, message
        valid, message = validator.validate_book_id(book_id)
        if not valid:
            return False, message
        try:
            with db_manager.transaction() as tx:
                records = tx.query(
                    "SELECT RecordId, BorrowTime FROM user_book WHERE StudentId = ? AND BookId = ? "
                    "AND BorrowState = 1 ORDER BY BorrowTime, RecordId LIMIT 1",
                    (student_id, book_id))
                if not records:
                    return False, "No active loan of this book was found for this student ID."
                borrowed_on = date.fromisoformat(str(records[0]["BorrowTime"])[:10])
                returned_on = date.today()
                if returned_on < borrowed_on:
                    return False, "Return time must not be earlier than the borrow time."
                tx.update(
                    "UPDATE user_book SET BorrowState = 0, ReturnTime = ?, "
                    "UpdateTime = CURRENT_TIMESTAMP WHERE RecordId = ?",
                    (returned_on.isoformat(), records[0]["RecordId"]))
                tx.update(
                    "UPDATE book SET NumCanBorrow = MIN(NumCanBorrow + 1, NumStorage), "
                    "UpdateTime = CURRENT_TIMESTAMP WHERE BookId = ?", (book_id,))
                names = tx.query("SELECT BookName FROM book WHERE BookId = ?", (book_id,))
                head = tx.query(
                    "SELECT StudentId FROM user_book WHERE BookId = ? AND BorrowState = 0 "
                    "AND BookingState > 0 ORDER BY BookingState LIMIT 1", (book_id,))
        except DatabaseError as exc:
            return False, str(exc)

        title = names[0]["BookName"] if names else book_id
        overdue_days = (returned_on - borrowed_on).days - LOAN_PERIOD_DAYS
        message = f"Return successful: '{title}' (ID: {book_id}) returned on {returned_on.isoformat()}."
        if overdue_days > 0:
            message += f" The loan was overdue by {overdue_days} day(s)."
        if head:
            message += (f" Reservation queue: student '{head[0]['StudentId']}' is next and has been "
                        f"notified that the book is available.")
        log_operation("BOOK_RETURN", current_operator_id(),
                      f"Student '{student_id}' returned '{book_id}'")
        return True, message

    def reserve_book(self, student_id, book_id):
        """Join the reservation queue for a book that is out of stock. Returns (success, message)."""
        valid, message = validator.validate_student_id(student_id)
        if not valid:
            return False, message
        valid, message = validator.validate_book_id(book_id)
        if not valid:
            return False, message
        try:
            with db_manager.transaction() as tx:
                users = tx.query("SELECT StudentId FROM user WHERE StudentId = ?", (student_id,))
                if not users:
                    return False, f"Student ID '{student_id}' is not registered."
                books = tx.query(
                    "SELECT BookName, NumStorage, NumCanBorrow, NumBookinged FROM book WHERE BookId = ?",
                    (book_id,))
                if not books:
                    return False, f"Book ID '{book_id}' does not exist."
                name = books[0]["BookName"]
                storage = int(books[0]["NumStorage"] or 0)
                available = int(books[0]["NumCanBorrow"] or 0)
                queued = int(books[0]["NumBookinged"] or 0)
                if available > queued:
                    return False, f"'{name}' is currently available. Please borrow it directly."
                existing = tx.query(
                    "SELECT BookingState FROM user_book WHERE StudentId = ? AND BookId = ? "
                    "AND BorrowState = 0 AND BookingState > 0", (student_id, book_id))
                if existing:
                    return False, (f"You are already in the reservation queue for '{name}' "
                                   f"(queue number {existing[0]['BookingState']}).")
                if queued >= storage:
                    return False, f"The reservation queue for '{name}' is full."
                position = queued + 1
                tx.update(
                    "INSERT INTO user_book (StudentId, BookId, BorrowTime, ReturnTime, BorrowState, "
                    "BookingState) VALUES (?, ?, ?, NULL, 0, ?)",
                    (student_id, book_id, _today_text(), position))
                tx.update(
                    "UPDATE book SET NumBookinged = NumBookinged + 1, UpdateTime = CURRENT_TIMESTAMP "
                    "WHERE BookId = ?", (book_id,))
        except DatabaseError as exc:
            return False, str(exc)
        log_operation("BOOK_RESERVE", current_operator_id(),
                      f"Student '{student_id}' reserved '{book_id}' (queue {position})")
        return True, (f"Reservation successful for '{name}' (ID: {book_id}). "
                      f"Your queue number is {position}.")

    def get_user_circulation(self, student_id):
        """Return {'current': [Loan], 'reservations': [Loan], 'history': [Loan]} for a user."""
        result = {"current": [], "reservations": [], "history": []}
        try:
            rows = db_manager.execute_query(
                "SELECT ub.*, b.BookName AS BookName FROM user_book ub "
                "LEFT JOIN book b ON b.BookId = ub.BookId WHERE ub.StudentId = ? "
                "ORDER BY ub.BorrowTime DESC, ub.RecordId DESC", (student_id,))
        except DatabaseError:
            return result
        for row in rows:
            loan = Loan.from_row(row)
            if loan.borrow_state:
                result["current"].append(loan)
            elif loan.booking_state > 0:
                result["reservations"].append(loan)
            else:
                result["history"].append(loan)
        return result

    def list_active_loans(self):
        """Return all currently borrowed copies (list of Loan)."""
        try:
            rows = db_manager.execute_query(
                "SELECT ub.*, b.BookName AS BookName FROM user_book ub "
                "LEFT JOIN book b ON b.BookId = ub.BookId WHERE ub.BorrowState = 1 "
                "ORDER BY ub.BorrowTime, ub.RecordId")
        except DatabaseError:
            return []
        return [Loan.from_row(row) for row in rows]

    def list_reservations(self):
        """Return all reservation queue entries ordered by book and queue position."""
        try:
            rows = db_manager.execute_query(
                "SELECT ub.*, b.BookName AS BookName FROM user_book ub "
                "LEFT JOIN book b ON b.BookId = ub.BookId WHERE ub.BorrowState = 0 "
                "AND ub.BookingState > 0 ORDER BY ub.BookId, ub.BookingState")
        except DatabaseError:
            return []
        return [Loan.from_row(row) for row in rows]


borrow_service = BorrowService()
