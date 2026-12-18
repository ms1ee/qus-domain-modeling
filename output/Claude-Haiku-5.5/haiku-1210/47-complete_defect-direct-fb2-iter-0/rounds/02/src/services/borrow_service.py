"""Circulation service: borrowing, returning, reserving and circulation queries."""
import sqlite3
from datetime import date, timedelta

from config import settings
from services.auth_service import auth_service, current_operator_id  # noqa: F401
from services.book_service import book_service
from services.user_service import user_service
from utils.database import db_manager
from utils.logger import log_error, log_operation


class BorrowError(Exception):
    """A business rule violation that is reported to the user."""


def _clean(value):
    return "" if value is None else str(value).strip()


def _parse_date(text):
    try:
        return date.fromisoformat(str(text)[:10])
    except ValueError:
        return None


def _due_date(borrow_date):
    return borrow_date + timedelta(days=settings.LOAN_PERIOD_DAYS)


def _fetch_book(tx, book_id):
    rows = tx.query("SELECT * FROM book WHERE BookId = ?", (book_id,))
    if not rows:
        raise BorrowError("Book not found.")
    return rows[0]


def _active_loan_count(tx, student_id):
    rows = tx.query("SELECT COUNT(*) AS c FROM user_book WHERE StudentId = ? AND BorrowState = 1",
                    (student_id,))
    return int(rows[0]["c"]) if rows else 0


class BorrowService:
    """Implements borrow, return and reservation rules inside database transactions."""

    def _check_ids(self, student_id, book_id):
        if not student_id:
            return "Student ID cannot be empty."
        if not book_id:
            return "Book ID cannot be empty."
        if user_service.get_user_by_id(student_id) is None:
            return f"User '{student_id}' does not exist."
        return None

    def _run(self, action_name, student_id, book_id, operation):
        error = self._check_ids(student_id, book_id)
        if error:
            return False, error
        try:
            with db_manager.transaction() as tx:
                message = operation(tx)
        except BorrowError as exc:
            return False, str(exc)
        except sqlite3.Error as exc:
            log_error(action_name, f"student={student_id} book={book_id} error={exc}")
            return False, "The operation failed due to a database error. Please try again."
        log_operation(action_name, student_id, f"book={book_id}")
        return True, message

    def borrow_book(self, student_id, book_id):
        """Borrow a book. Enforces authentication, duplicate, stock, queue and borrowing limit rules."""
        sid, bid = _clean(student_id), _clean(book_id)
        current = auth_service.current_user
        if current is None:
            return False, "You must be logged in to borrow books."
        if current.get("StudentId") != sid and int(current.get("IsAdmin", 0) or 0) != 1:
            return False, "You can only borrow books for your own account."
        today = date.today()

        def operation(tx):
            book = _fetch_book(tx, bid)
            if tx.query("SELECT id FROM user_book WHERE StudentId = ? AND BookId = ? AND BorrowState = 1",
                        (sid, bid)):
                raise BorrowError("You already have this book on loan. Return it before borrowing again.")
            if _active_loan_count(tx, sid) >= settings.MAX_BORROW_LIMIT:
                raise BorrowError(
                    f"Borrowing limit reached: you may hold at most {settings.MAX_BORROW_LIMIT} "
                    "books at a time. Return a book first."
                )
            can = int(book["NumCanBorrow"] or 0)
            queued = int(book["NumBookinged"] or 0)
            reserved = tx.query(
                "SELECT id, BookingState FROM user_book WHERE StudentId = ? AND BookId = ? "
                "AND BorrowState = 0 AND BookingState > 0",
                (sid, bid),
            )
            if reserved:
                record = reserved[0]
                position = int(record["BookingState"])
                if can < position:
                    raise BorrowError(
                        f"No copy is available for you yet. Your reservation queue number is {position} "
                        f"and {can} copy(ies) are currently available."
                    )
                tx.update(
                    "UPDATE user_book SET BorrowState = 1, BookingState = 0, BorrowTime = ?, "
                    "ReturnTime = NULL, UpdateTime = CURRENT_TIMESTAMP WHERE id = ?",
                    (today.isoformat(), record["id"]),
                )
                tx.update(
                    "UPDATE user_book SET BookingState = BookingState - 1, UpdateTime = CURRENT_TIMESTAMP "
                    "WHERE BookId = ? AND BorrowState = 0 AND BookingState > ?",
                    (bid, position),
                )
                tx.update(
                    "UPDATE book SET NumCanBorrow = NumCanBorrow - 1, NumBookinged = NumBookinged - 1, "
                    "UpdateTime = CURRENT_TIMESTAMP WHERE BookId = ?",
                    (bid,),
                )
                prefix = "Your reservation was fulfilled. "
            else:
                if can - queued <= 0:
                    raise BorrowError(
                        "Insufficient stock: no copies are available. "
                        "You can reserve this book to join the reservation queue."
                    )
                tx.update(
                    "INSERT INTO user_book (StudentId, BookId, BorrowTime, BorrowState, BookingState) "
                    "VALUES (?, ?, ?, 1, 0)",
                    (sid, bid, today.isoformat()),
                )
                tx.update(
                    "UPDATE book SET NumCanBorrow = NumCanBorrow - 1, UpdateTime = CURRENT_TIMESTAMP "
                    "WHERE BookId = ?",
                    (bid,),
                )
                prefix = ""
            due = _due_date(today)
            return (f"{prefix}Borrow successful: '{book['BookName']}' (ID {bid}). "
                    f"Available copies decreased by 1. Due date: {due.isoformat()}.")

        return self._run("BORROW", sid, bid, operation)

    def return_book(self, student_id, book_id):
        """Return a borrowed book, restoring stock and checking the reservation queue. Returns (bool, str)."""
        sid, bid = _clean(student_id), _clean(book_id)
        today = date.today()
        info = {}

        def operation(tx):
            loans = tx.query(
                "SELECT id, BorrowTime FROM user_book WHERE StudentId = ? AND BookId = ? "
                "AND BorrowState = 1 ORDER BY BorrowTime, id LIMIT 1",
                (sid, bid),
            )
            if not loans:
                raise BorrowError("No active loan of this book was found for this student.")
            loan = loans[0]
            tx.update(
                "UPDATE user_book SET BorrowState = 0, ReturnTime = ?, UpdateTime = CURRENT_TIMESTAMP "
                "WHERE id = ?",
                (today.isoformat(), loan["id"]),
            )
            tx.update(
                "UPDATE book SET NumCanBorrow = NumCanBorrow + 1, UpdateTime = CURRENT_TIMESTAMP "
                "WHERE BookId = ?",
                (bid,),
            )
            book = _fetch_book(tx, bid)
            borrowed_on = _parse_date(loan["BorrowTime"]) or today
            days = (today - borrowed_on).days
            notes = [f"Return successful: '{book['BookName']}' (ID {bid}). "
                     f"Available copies increased by 1. Return date: {today.isoformat()}."]
            if days > settings.LOAN_PERIOD_DAYS:
                notes.append(f"Note: this book was returned overdue ({days} days on loan).")
            queue = tx.query(
                "SELECT StudentId, BookingState FROM user_book WHERE BookId = ? AND BorrowState = 0 "
                "AND BookingState > 0 ORDER BY BookingState LIMIT 1",
                (bid,),
            )
            if queue:
                first = queue[0]["StudentId"]
                info["notify"] = first
                notes.append(f"Reservation notice: user {first} (queue position 1) can now borrow this book.")
            return " ".join(notes)

        ok, message = self._run("RETURN", sid, bid, operation)
        if ok and info.get("notify"):
            log_operation("RESERVATION_NOTICE", info["notify"], f"book={bid} available for queue head")
        return ok, message

    def reserve_book(self, student_id, book_id):
        """Join the reservation queue for an out-of-stock book. Returns (bool, str)."""
        sid, bid = _clean(student_id), _clean(book_id)
        today = date.today()

        def operation(tx):
            book = _fetch_book(tx, bid)
            can = int(book["NumCanBorrow"] or 0)
            queued = int(book["NumBookinged"] or 0)
            total = int(book["NumStorage"] or 0)
            if tx.query("SELECT id FROM user_book WHERE StudentId = ? AND BookId = ? AND BorrowState = 1",
                        (sid, bid)):
                raise BorrowError("You already have this book on loan.")
            existing = tx.query(
                "SELECT BookingState FROM user_book WHERE StudentId = ? AND BookId = ? "
                "AND BorrowState = 0 AND BookingState > 0",
                (sid, bid),
            )
            if existing:
                raise BorrowError(
                    f"You are already in the reservation queue (queue number {existing[0]['BookingState']})."
                )
            if total == 0:
                raise BorrowError("This book has no stock, so it cannot be reserved.")
            if can - queued > 0:
                raise BorrowError("Copies are available now. Please borrow the book directly instead of reserving it.")
            if queued >= total:
                raise BorrowError("The reservation queue is full (reservations cannot exceed the stock quantity).")
            position = queued + 1
            tx.update(
                "INSERT INTO user_book (StudentId, BookId, BorrowTime, BorrowState, BookingState) "
                "VALUES (?, ?, ?, 0, ?)",
                (sid, bid, today.isoformat(), position),
            )
            tx.update(
                "UPDATE book SET NumBookinged = NumBookinged + 1, UpdateTime = CURRENT_TIMESTAMP WHERE BookId = ?",
                (bid,),
            )
            return (f"Reservation successful for '{book['BookName']}'. "
                    f"Your queue number is {position}.")

        return self._run("RESERVE", sid, bid, operation)

    def cancel_reservation(self, student_id, book_id):
        """Cancel a reservation and close the gap in the queue. Returns (bool, str)."""
        sid, bid = _clean(student_id), _clean(book_id)

        def operation(tx):
            rows = tx.query(
                "SELECT id, BookingState FROM user_book WHERE StudentId = ? AND BookId = ? "
                "AND BorrowState = 0 AND BookingState > 0",
                (sid, bid),
            )
            if not rows:
                raise BorrowError("You have no reservation for this book.")
            position = int(rows[0]["BookingState"])
            tx.update("DELETE FROM user_book WHERE id = ?", (rows[0]["id"],))
            tx.update(
                "UPDATE user_book SET BookingState = BookingState - 1, UpdateTime = CURRENT_TIMESTAMP "
                "WHERE BookId = ? AND BorrowState = 0 AND BookingState > ?",
                (bid, position),
            )
            tx.update(
                "UPDATE book SET NumBookinged = NumBookinged - 1, UpdateTime = CURRENT_TIMESTAMP WHERE BookId = ?",
                (bid,),
            )
            return "Reservation cancelled."

        return self._run("CANCEL_RESERVATION", sid, bid, operation)

    def get_user_records(self, student_id):
        """Return current loans, reservations and history for a user, or None if the user is unknown."""
        sid = _clean(student_id)
        if user_service.get_user_by_id(sid) is None:
            return None
        rows = db_manager.execute_query(
            "SELECT ub.id, ub.BookId, ub.BorrowTime, ub.ReturnTime, ub.BorrowState, ub.BookingState, "
            "b.BookName FROM user_book ub LEFT JOIN book b ON b.BookId = ub.BookId "
            "WHERE ub.StudentId = ? ORDER BY ub.id DESC",
            (sid,),
        )
        today = date.today()
        current, reservations, history = [], [], []
        for row in rows:
            item = dict(row)
            if int(row["BorrowState"] or 0) == 1:
                borrowed = _parse_date(row["BorrowTime"]) or today
                due = _due_date(borrowed)
                item["DueDate"] = due.isoformat()
                item["Overdue"] = "OVERDUE" if today > due else "On loan"
                current.append(item)
            elif int(row["BookingState"] or 0) > 0:
                reservations.append(item)
            else:
                history.append(item)
        return {"current": current, "reservations": reservations, "history": history}

    def get_active_loans(self):
        """Return all active loans with due dates and overdue flags."""
        rows = db_manager.execute_query(
            "SELECT ub.StudentId, ub.BookId, b.BookName, ub.BorrowTime FROM user_book ub "
            "LEFT JOIN book b ON b.BookId = ub.BookId WHERE ub.BorrowState = 1 "
            "ORDER BY ub.BorrowTime, ub.id"
        )
        today = date.today()
        result = []
        for row in rows:
            item = dict(row)
            due = _due_date(_parse_date(row["BorrowTime"]) or today)
            item["DueDate"] = due.isoformat()
            item["Status"] = "OVERDUE" if today > due else "On loan"
            result.append(item)
        return result

    def get_book_status(self, book_id):
        """Return book details, current loans and reservation queue, or None if the book is unknown."""
        bid = _clean(book_id)
        book = book_service.get_book_by_id(bid)
        if book is None:
            return None
        today = date.today()
        loan_rows = db_manager.execute_query(
            "SELECT StudentId, BorrowTime FROM user_book WHERE BookId = ? AND BorrowState = 1 "
            "ORDER BY BorrowTime, id",
            (bid,),
        )
        loans = []
        for row in loan_rows:
            due = _due_date(_parse_date(row["BorrowTime"]) or today)
            loans.append({
                "StudentId": row["StudentId"],
                "BorrowTime": row["BorrowTime"],
                "DueDate": due.isoformat(),
                "Overdue": "Yes" if today > due else "No",
            })
        reservations = db_manager.execute_query(
            "SELECT StudentId, BookingState, BorrowTime FROM user_book WHERE BookId = ? "
            "AND BorrowState = 0 AND BookingState > 0 ORDER BY BookingState",
            (bid,),
        )
        return {"book": book, "loans": loans, "reservations": reservations}


borrow_service = BorrowService()
