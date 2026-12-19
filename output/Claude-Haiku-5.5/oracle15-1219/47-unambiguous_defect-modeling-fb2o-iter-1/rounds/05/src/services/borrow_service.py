"""Circulation logic: borrowing, returning, reservations and circulation queries."""
from datetime import date, timedelta

from config.settings import LOAN_LIMITS, LOAN_PERIOD_DAYS
from models.book import Book
from models.loan import Loan, Reservation, parse_date
from models.user import User
from services.auth_service import auth_service
from utils.database import DatabaseError, db_manager, fetch_all, fetch_scalar
from utils.logger import log_operation
from utils.validators import validator


def _check_identity(student_id):
    current = auth_service.current_user
    if current is None:
        return "You must log in before performing circulation operations."
    if current.student_id != student_id and not current.is_admin:
        return "You can only perform circulation operations on your own account."
    return ""


def _queue(conn, book_id):
    return fetch_all(
        conn,
        "SELECT StudentId, BookingState FROM user_book WHERE BookId = ? "
        "AND BookingState > 0 AND BorrowState = 0 ORDER BY BookingState",
        (book_id,),
    )


def _remove_from_queue(conn, student_id, book_id, position):
    conn.execute(
        "UPDATE user_book SET BookingState = 0, UpdateTime = CURRENT_TIMESTAMP "
        "WHERE StudentId = ? AND BookId = ?",
        (student_id, book_id),
    )
    conn.execute(
        "UPDATE user_book SET BookingState = BookingState - 1, UpdateTime = CURRENT_TIMESTAMP "
        "WHERE BookId = ? AND BookingState > ?",
        (book_id, position),
    )
    remaining = len(_queue(conn, book_id))
    conn.execute(
        "UPDATE book SET NumBookinged = ?, UpdateTime = CURRENT_TIMESTAMP WHERE BookId = ?",
        (remaining, book_id),
    )


def _load_user(conn, student_id):
    rows = fetch_all(conn, "SELECT * FROM user WHERE StudentId = ?", (student_id,))
    return User.from_row(rows[0]) if rows else None


def _load_book(conn, book_id):
    rows = fetch_all(conn, "SELECT * FROM book WHERE BookId = ?", (book_id,))
    return Book.from_row(rows[0]) if rows else None


class BorrowService:
    def borrow_limit_for(self, user):
        return LOAN_LIMITS["admin"] if user.is_admin else LOAN_LIMITS["user"]

    def _annotate_loan(self, row):
        loan = Loan.from_row(row)
        due = loan.due_date
        row["due_date"] = due.isoformat() if due else "-"
        row["overdue"] = loan.is_overdue()
        return row

    # ----- borrowing -------------------------------------------------------
    def borrow_book(self, student_id, book_id):
        student_id = (student_id or "").strip()
        book_id = (book_id or "").strip()
        ok, error = validator.validate_book_id(book_id)
        if not ok:
            return False, error
        error = _check_identity(student_id)
        if error:
            return False, error

        today = date.today()
        due = today + timedelta(days=LOAN_PERIOD_DAYS)
        try:
            with db_manager.transaction() as conn:
                user = _load_user(conn, student_id)
                if user is None:
                    return False, f"User '{student_id}' was not found."
                book = _load_book(conn, book_id)
                if book is None:
                    return False, f"Book '{book_id}' does not exist."

                rows = fetch_all(
                    conn, "SELECT * FROM user_book WHERE StudentId = ? AND BookId = ?",
                    (student_id, book_id),
                )
                record = rows[0] if rows else None
                if record and record["BorrowState"]:
                    return False, (f"You have already borrowed '{book.book_name}'. "
                                   "Return it before borrowing again.")

                limit = self.borrow_limit_for(user)
                active = fetch_scalar(
                    conn, "SELECT COUNT(*) FROM user_book WHERE StudentId = ? AND BorrowState = 1",
                    (student_id,),
                )
                if active >= limit:
                    return False, (f"Borrowing limit reached ({limit} books for your account type). "
                                   "Return a book before borrowing another.")

                if book.num_can_borrow <= 0 or book.num_storage <= 0:
                    return False, (f"'{book.book_name}' is out of stock. Use the reservation "
                                   "feature to join the waiting queue.")

                waiting = _queue(conn, book_id)
                my_position = int(record["BookingState"]) if record else 0
                if waiting and waiting[0]["StudentId"] != student_id:
                    if my_position:
                        return False, (f"Your reservation is at position {my_position}; "
                                       "the copy is held for the reader at position 1.")
                    return False, (f"Available copies are held for {len(waiting)} reader(s) "
                                   "in the reservation queue. Please reserve the book instead.")

                if record and record["BookingState"] > 0:
                    _remove_from_queue(conn, student_id, book_id, record["BookingState"])
                if record:
                    conn.execute(
                        "UPDATE user_book SET BorrowTime = ?, ReturnTime = NULL, BorrowState = 1, "
                        "BookingState = 0, UpdateTime = CURRENT_TIMESTAMP "
                        "WHERE StudentId = ? AND BookId = ?",
                        (today.isoformat(), student_id, book_id),
                    )
                else:
                    conn.execute(
                        "INSERT INTO user_book (StudentId, BookId, BorrowTime, ReturnTime, "
                        "BorrowState, BookingState, CreateTime, UpdateTime) "
                        "VALUES (?, ?, ?, NULL, 1, 0, CURRENT_TIMESTAMP, CURRENT_TIMESTAMP)",
                        (student_id, book_id, today.isoformat()),
                    )
                conn.execute(
                    "UPDATE book SET NumStorage = NumStorage - 1, NumCanBorrow = NumCanBorrow - 1, "
                    "UpdateTime = CURRENT_TIMESTAMP WHERE BookId = ?",
                    (book_id,),
                )
        except DatabaseError:
            return False, "Borrowing failed because of a database error. No changes were made."

        log_operation("BORROW", student_id, f"book_id={book_id}")
        return True, (f"Borrow successful: '{book.book_name}' ({book_id}). "
                      f"Borrow date {today.isoformat()}, due date {due.isoformat()}. "
                      f"Remaining stock: {book.num_storage - 1}.")

    # ----- returning -------------------------------------------------------
    def return_book(self, student_id, book_id):
        student_id = (student_id or "").strip()
        book_id = (book_id or "").strip()
        ok, error = validator.validate_book_id(book_id)
        if not ok:
            return False, error
        error = _check_identity(student_id)
        if error:
            return False, error

        today = date.today()
        try:
            with db_manager.transaction() as conn:
                rows = fetch_all(
                    conn,
                    "SELECT * FROM user_book WHERE StudentId = ? AND BookId = ? AND BorrowState = 1",
                    (student_id, book_id),
                )
                if not rows:
                    return False, "No active loan of this book was found for the account."
                record = rows[0]
                book = _load_book(conn, book_id)
                book_name = book.book_name if book else book_id

                borrowed = parse_date(record["BorrowTime"])
                due = borrowed + timedelta(days=LOAN_PERIOD_DAYS) if borrowed else None

                conn.execute(
                    "UPDATE user_book SET BorrowState = 0, ReturnTime = ?, "
                    "UpdateTime = CURRENT_TIMESTAMP WHERE StudentId = ? AND BookId = ?",
                    (today.isoformat(), student_id, book_id),
                )
                conn.execute(
                    "UPDATE book SET NumStorage = NumStorage + 1, NumCanBorrow = NumCanBorrow + 1, "
                    "UpdateTime = CURRENT_TIMESTAMP WHERE BookId = ?",
                    (book_id,),
                )
                waiting = _queue(conn, book_id)
        except DatabaseError:
            return False, "Return failed because of a database error. No changes were made."

        message = f"Return successful: '{book_name}'. Stock increased by 1."
        if due and today > due:
            message += f" Note: the book was returned {(today - due).days} day(s) overdue."
        if waiting:
            message += (f" Reservation queue: reader {waiting[0]['StudentId']} is next "
                        "(queue position 1) and has been notified.")
            log_operation("RESERVATION_NOTIFY", waiting[0]["StudentId"],
                          f"book_id={book_id} is available")
        log_operation("RETURN", student_id, f"book_id={book_id}")
        return True, message

    # ----- reservations ----------------------------------------------------
    def reserve_book(self, student_id, book_id):
        student_id = (student_id or "").strip()
        book_id = (book_id or "").strip()
        ok, error = validator.validate_book_id(book_id)
        if not ok:
            return False, error
        error = _check_identity(student_id)
        if error:
            return False, error

        try:
            with db_manager.transaction() as conn:
                user = _load_user(conn, student_id)
                if user is None:
                    return False, f"User '{student_id}' was not found."
                book = _load_book(conn, book_id)
                if book is None:
                    return False, f"Book '{book_id}' does not exist."

                rows = fetch_all(
                    conn, "SELECT * FROM user_book WHERE StudentId = ? AND BookId = ?",
                    (student_id, book_id),
                )
                record = rows[0] if rows else None
                if record and record["BorrowState"]:
                    return False, "You are currently borrowing this book; a reservation is not needed."
                if record and record["BookingState"] > 0:
                    return False, (f"You are already in the reservation queue at position "
                                   f"{record['BookingState']}.")
                if book.num_can_borrow > 0 and book.num_storage > 0:
                    return False, "Copies are available now. Please borrow the book directly."

                copies_out = fetch_scalar(
                    conn, "SELECT COUNT(*) FROM user_book WHERE BookId = ? AND BorrowState = 1",
                    (book_id,),
                )
                if copies_out == 0:
                    return False, "No copies are on loan for this book, so no reservation queue exists."
                waiting = _queue(conn, book_id)
                if len(waiting) >= copies_out:
                    return False, (f"The reservation queue is full ({copies_out} position(s), "
                                   "equal to the copies on loan).")
                position = len(waiting) + 1

                if record:
                    conn.execute(
                        "UPDATE user_book SET BookingState = ?, UpdateTime = CURRENT_TIMESTAMP "
                        "WHERE StudentId = ? AND BookId = ?",
                        (position, student_id, book_id),
                    )
                else:
                    conn.execute(
                        "INSERT INTO user_book (StudentId, BookId, BorrowTime, ReturnTime, "
                        "BorrowState, BookingState, CreateTime, UpdateTime) "
                        "VALUES (?, ?, ?, NULL, 0, ?, CURRENT_TIMESTAMP, CURRENT_TIMESTAMP)",
                        (student_id, book_id, date.today().isoformat(), position),
                    )
                conn.execute(
                    "UPDATE book SET NumBookinged = ?, UpdateTime = CURRENT_TIMESTAMP WHERE BookId = ?",
                    (position, book_id),
                )
        except DatabaseError:
            return False, "Reservation failed because of a database error. No changes were made."

        log_operation("RESERVE", student_id, f"book_id={book_id} queue={position}")
        return True, f"Reservation successful for '{book.book_name}'. Your queue number is {position}."

    def cancel_reservation(self, student_id, book_id):
        student_id = (student_id or "").strip()
        book_id = (book_id or "").strip()
        error = _check_identity(student_id)
        if error:
            return False, error
        try:
            with db_manager.transaction() as conn:
                rows = fetch_all(
                    conn,
                    "SELECT * FROM user_book WHERE StudentId = ? AND BookId = ? "
                    "AND BorrowState = 0 AND BookingState > 0",
                    (student_id, book_id),
                )
                if not rows:
                    return False, "No active reservation was found for this book."
                position = rows[0]["BookingState"]
                _remove_from_queue(conn, student_id, book_id, position)
                conn.execute(
                    "DELETE FROM user_book WHERE StudentId = ? AND BookId = ? "
                    "AND BorrowState = 0 AND ReturnTime IS NULL",
                    (student_id, book_id),
                )
        except DatabaseError:
            return False, "Cancellation failed because of a database error."
        log_operation("RESERVATION_CANCEL", student_id, f"book_id={book_id}")
        return True, "Your reservation has been cancelled."

    # ----- queries ---------------------------------------------------------
    def get_user_history(self, student_id):
        """Return {'borrowing': [...], 'reservations': [...], 'returned': [...]}."""
        try:
            rows = db_manager.execute_query(
                "SELECT ub.*, b.BookName AS BookName FROM user_book ub "
                "LEFT JOIN book b ON b.BookId = ub.BookId WHERE ub.StudentId = ? "
                "ORDER BY ub.BorrowTime DESC, ub.BookId",
                ((student_id or "").strip(),),
            )
        except DatabaseError:
            return {"borrowing": [], "reservations": [], "returned": []}
        borrowing, reservations, returned = [], [], []
        for row in rows:
            if row["BorrowState"]:
                borrowing.append(self._annotate_loan(row))
            elif row["BookingState"] and row["BookingState"] > 0:
                row["queue_position"] = row["BookingState"]
                reservations.append(row)
            elif row["ReturnTime"]:
                returned.append(row)
        return {"borrowing": borrowing, "reservations": reservations, "returned": returned}

    def get_active_loans(self):
        try:
            rows = db_manager.execute_query(
                "SELECT ub.StudentId, ub.BookId, ub.BorrowTime, ub.BorrowState, b.BookName "
                "FROM user_book ub LEFT JOIN book b ON b.BookId = ub.BookId "
                "WHERE ub.BorrowState = 1 ORDER BY ub.BorrowTime"
            )
        except DatabaseError:
            return []
        return [self._annotate_loan(row) for row in rows]

    def get_overdue_loans(self):
        return [row for row in self.get_active_loans() if row["overdue"]]

    def get_reservations(self):
        try:
            rows = db_manager.execute_query(
                "SELECT ub.StudentId, ub.BookId, ub.BookingState, b.BookName "
                "FROM user_book ub LEFT JOIN book b ON b.BookId = ub.BookId "
                "WHERE ub.BookingState > 0 AND ub.BorrowState = 0 "
                "ORDER BY ub.BookId, ub.BookingState"
            )
        except DatabaseError:
            return []
        for row in rows:
            reservation = Reservation.from_row({**row, "BookingState": row["BookingState"]})
            row["queue_position"] = reservation.queue_position
        return rows


borrow_service = BorrowService()
