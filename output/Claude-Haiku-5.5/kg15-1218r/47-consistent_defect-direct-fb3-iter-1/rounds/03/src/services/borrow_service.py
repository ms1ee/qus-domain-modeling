"""Circulation services: borrowing, returning, reservations and loan queries.

Circulation is handled per book ID. When several book records share an ID, the copies of
all of them are treated as one pool, and each change is applied to one of those records.
"""
import datetime

from config.settings import (
    BORROW_LIMIT_ADMIN,
    BORROW_LIMIT_USER,
    MAX_COPIES_PER_USER_BOOK,
    due_date_for,
    is_overdue,
)
from services.auth_service import auth_service
from utils.database import DatabaseError, db_manager, tx_query, tx_update
from utils.logger import log_operation
from utils.validators import validator

BOOK_NAMES_SUB = "(SELECT BookId, MIN(BookName) AS BookName FROM book GROUP BY BookId)"


def _today():
    return datetime.date.today().isoformat()


def _book_rows(conn, bid):
    return tx_query(
        conn,
        "SELECT BookRowId, BookName, NumStorage, NumCanBorrow, NumBookinged FROM book "
        "WHERE BookId = ? ORDER BY BookRowId",
        (bid,),
    )


class BorrowService:
    """Borrowing, returning and reservation business rules."""

    @staticmethod
    def _normalize(student_id, book_id):
        ok, msg = validator.validate_student_id(student_id)
        if not ok:
            return None, None, msg
        ok, msg = validator.validate_book_id(book_id)
        if not ok:
            return None, None, msg
        return str(student_id).strip(), str(book_id).strip(), ""

    def borrow_book(self, student_id, book_id):
        """Borrow one copy of a book. Returns (success, message)."""
        sid, bid, err = self._normalize(student_id, book_id)
        if err:
            return False, err
        today = _today()
        try:
            with db_manager.transaction() as conn:
                users = tx_query(conn, "SELECT StudentId, IsAdmin FROM user WHERE StudentId = ?", (sid,))
                if not users:
                    return False, (
                        f"Authentication failed: student ID '{sid}' is not registered. "
                        "Please log in or register before borrowing."
                    )
                books = _book_rows(conn, bid)
                if not books:
                    return False, "Book not found."
                title = books[0]["BookName"]

                held = tx_query(
                    conn,
                    "SELECT COUNT(*) AS n FROM user_book WHERE StudentId = ? AND BookId = ? AND BorrowState = 1",
                    (sid, bid),
                )[0]["n"]
                if held >= MAX_COPIES_PER_USER_BOOK:
                    return False, (
                        f"Duplicate borrow blocked: '{title}' is already borrowed by the current user "
                        f"({held} copies; the maximum is {MAX_COPIES_PER_USER_BOOK} per book)."
                    )

                shelf = [row for row in books if int(row["NumCanBorrow"] or 0) > 0]
                if not shelf:
                    return False, f"Insufficient stock: '{title}' is out of stock. You can reserve it instead."

                limit = BORROW_LIMIT_ADMIN if int(users[0]["IsAdmin"] or 0) == 1 else BORROW_LIMIT_USER
                total = tx_query(
                    conn, "SELECT COUNT(*) AS n FROM user_book WHERE StudentId = ? AND BorrowState = 1", (sid,)
                )[0]["n"]
                if total >= limit:
                    return False, f"Borrowing limit reached: you may hold at most {limit} books at a time."

                tx_update(
                    conn,
                    "INSERT INTO user_book (StudentId, BookId, BorrowTime, ReturnTime, BorrowState, BookingState) "
                    "VALUES (?, ?, ?, NULL, 1, 0)",
                    (sid, bid, today),
                )
                tx_update(
                    conn,
                    "UPDATE book SET NumCanBorrow = NumCanBorrow - 1, UpdateTime = CURRENT_TIMESTAMP "
                    "WHERE BookRowId = ?",
                    (shelf[0]["BookRowId"],),
                )
        except DatabaseError:
            return False, "Borrowing failed because of a database error. Please try again."
        log_operation("borrow_book", sid, f"book_id={bid}; title={title}")
        return True, (
            f"Borrowed '{title}' successfully. Borrow date: {today}, "
            f"due date: {due_date_for(today)}."
        )

    def return_book(self, student_id, book_id):
        """Return one borrowed copy. The first reservation in the queue receives the copy."""
        sid, bid, err = self._normalize(student_id, book_id)
        if err:
            return False, err
        today = _today()
        try:
            with db_manager.transaction() as conn:
                loans = tx_query(
                    conn,
                    "SELECT RecordId FROM user_book WHERE StudentId = ? AND BookId = ? AND BorrowState = 1 "
                    "ORDER BY BorrowTime, RecordId LIMIT 1",
                    (sid, bid),
                )
                if not loans:
                    return False, "No active loan was found for this student and book."
                tx_update(
                    conn,
                    "UPDATE user_book SET BorrowState = 0, ReturnTime = ?, UpdateTime = CURRENT_TIMESTAMP "
                    "WHERE RecordId = ?",
                    (today, loans[0]["RecordId"]),
                )
                books = _book_rows(conn, bid)
                message = f"Book returned successfully on {today}."
                queued = tx_query(
                    conn,
                    "SELECT RecordId, StudentId FROM user_book WHERE BookId = ? AND BookingState > 0 "
                    "ORDER BY BookingState, RecordId LIMIT 1",
                    (bid,),
                )
                if queued:
                    nxt = queued[0]
                    tx_update(
                        conn,
                        "UPDATE user_book SET BorrowState = 1, BookingState = 0, BorrowTime = ?, "
                        "ReturnTime = NULL, UpdateTime = CURRENT_TIMESTAMP WHERE RecordId = ?",
                        (today, nxt["RecordId"]),
                    )
                    tx_update(
                        conn,
                        "UPDATE user_book SET BookingState = BookingState - 1 WHERE BookId = ? AND BookingState > 0",
                        (bid,),
                    )
                    # The copy goes straight to the reserved user: available count unchanged,
                    # queue length decreases by one.
                    queued_rows = [row for row in books if int(row["NumBookinged"] or 0) > 0]
                    if queued_rows:
                        tx_update(
                            conn,
                            "UPDATE book SET NumBookinged = NumBookinged - 1, UpdateTime = CURRENT_TIMESTAMP "
                            "WHERE BookRowId = ?",
                            (queued_rows[0]["BookRowId"],),
                        )
                    message += (
                        f" The copy was assigned to the next reservation (student {nxt['StudentId']}); "
                        "a notification has been logged."
                    )
                    log_operation("reservation_fulfilled", nxt["StudentId"], f"book_id={bid}")
                else:
                    target = [row for row in books if int(row["NumCanBorrow"] or 0) < int(row["NumStorage"] or 0)]
                    row_id = (target or books)[0]["BookRowId"] if books else None
                    if row_id is not None:
                        tx_update(
                            conn,
                            "UPDATE book SET NumCanBorrow = NumCanBorrow + 1, UpdateTime = CURRENT_TIMESTAMP "
                            "WHERE BookRowId = ?",
                            (row_id,),
                        )
        except DatabaseError:
            return False, "Return failed because of a database error. Please try again."
        log_operation("return_book", sid, f"book_id={bid}")
        return True, message

    def reserve_book(self, student_id, book_id):
        """Join the reservation queue for an out-of-stock book. Returns (success, message)."""
        sid, bid, err = self._normalize(student_id, book_id)
        if err:
            return False, err
        try:
            with db_manager.transaction() as conn:
                if not tx_query(conn, "SELECT StudentId FROM user WHERE StudentId = ?", (sid,)):
                    return False, f"Student ID '{sid}' is not registered."
                books = _book_rows(conn, bid)
                if not books:
                    return False, "Book not found."
                title = books[0]["BookName"]
                available = sum(int(row["NumCanBorrow"] or 0) for row in books)
                if available > 0:
                    return False, f"'{title}' is currently available. Please borrow it instead of reserving."
                total = sum(int(row["NumStorage"] or 0) for row in books)
                reserved = sum(int(row["NumBookinged"] or 0) for row in books)
                if reserved >= total:
                    return False, "The reservation queue is full (reservations cannot exceed the stock quantity)."
                existing = tx_query(
                    conn,
                    "SELECT COUNT(*) AS n FROM user_book WHERE StudentId = ? AND BookId = ? "
                    "AND (BorrowState = 1 OR BookingState > 0)",
                    (sid, bid),
                )[0]["n"]
                if existing:
                    return False, "You already have an active loan or reservation for this book."
                slot = [row for row in books if int(row["NumBookinged"] or 0) < int(row["NumStorage"] or 0)]
                position = reserved + 1
                tx_update(
                    conn,
                    "INSERT INTO user_book (StudentId, BookId, BorrowTime, ReturnTime, BorrowState, BookingState) "
                    "VALUES (?, ?, ?, NULL, 0, ?)",
                    (sid, bid, _today(), position),
                )
                tx_update(
                    conn,
                    "UPDATE book SET NumBookinged = NumBookinged + 1, UpdateTime = CURRENT_TIMESTAMP "
                    "WHERE BookRowId = ?",
                    (slot[0]["BookRowId"],),
                )
        except DatabaseError:
            return False, "Reservation failed because of a database error. Please try again."
        log_operation("reserve_book", sid, f"book_id={bid}; queue={position}")
        return True, f"Reservation successful for '{title}'. Your queue number is {position}."

    def get_user_history(self, student_id):
        """Return current loans, reservations and past returns for a user, or None on error."""
        sid = str(student_id).strip()
        try:
            rows = db_manager.execute_query(
                "SELECT ub.RecordId, ub.StudentId, ub.BookId, b.BookName, ub.BorrowTime, ub.ReturnTime, "
                "ub.BorrowState, ub.BookingState FROM user_book ub "
                f"LEFT JOIN {BOOK_NAMES_SUB} b ON b.BookId = ub.BookId WHERE ub.StudentId = ? "
                "ORDER BY ub.BorrowTime DESC, ub.RecordId DESC",
                (sid,),
            )
        except DatabaseError:
            return None
        history = {"borrowing": [], "reservations": [], "returned": []}
        for row in rows:
            if int(row["BorrowState"] or 0) == 1:
                row["DueDate"] = due_date_for(row["BorrowTime"])
                row["Status"] = "OVERDUE" if is_overdue(row["DueDate"]) else "On loan"
                history["borrowing"].append(row)
            elif int(row["BookingState"] or 0) > 0:
                history["reservations"].append(row)
            else:
                history["returned"].append(row)
        return history

    def get_active_loans(self):
        """Return all current loans with student and book details and overdue flags."""
        try:
            rows = db_manager.execute_query(
                "SELECT ub.RecordId, ub.StudentId, u.Name AS StudentName, ub.BookId, b.BookName, ub.BorrowTime "
                "FROM user_book ub "
                f"JOIN {BOOK_NAMES_SUB} b ON b.BookId = ub.BookId "
                "LEFT JOIN user u ON u.StudentId = ub.StudentId "
                "WHERE ub.BorrowState = 1 ORDER BY ub.BorrowTime, ub.RecordId"
            )
        except DatabaseError:
            return []
        for row in rows:
            row["DueDate"] = due_date_for(row["BorrowTime"])
            row["Overdue"] = "YES" if is_overdue(row["DueDate"]) else "no"
        return rows

    def get_overdue_loans(self):
        return [row for row in self.get_active_loans() if row["Overdue"] == "YES"]

    def get_reservations(self):
        """Return all pending reservations ordered by book and queue position."""
        try:
            return db_manager.execute_query(
                "SELECT ub.StudentId, ub.BookId, b.BookName, ub.BookingState AS QueueNo FROM user_book ub "
                f"JOIN {BOOK_NAMES_SUB} b ON b.BookId = ub.BookId WHERE ub.BookingState > 0 "
                "ORDER BY ub.BookId, ub.BookingState"
            )
        except DatabaseError:
            return []


borrow_service = BorrowService()
