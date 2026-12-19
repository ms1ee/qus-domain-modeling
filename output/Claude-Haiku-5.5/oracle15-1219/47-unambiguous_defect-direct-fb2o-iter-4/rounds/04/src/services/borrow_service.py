"""Circulation service: borrowing, returning and reserving books."""
from datetime import date, datetime, timedelta

from config.settings import BORROW_LIMITS, LOAN_PERIOD_DAYS
from services.auth_service import auth_service
from utils.database import (
    DatabaseError,
    TransactionAbort,
    db_manager,
    fetch_one,
    renumber_reservation_queue,
)
from utils.logger import log_operation
from utils.validators import validator


def _parse_date(text):
    try:
        return datetime.strptime(str(text)[:10], "%Y-%m-%d").date()
    except (TypeError, ValueError):
        return None


class BorrowService:
    def _limit_for(self, user_row):
        if int(user_row.get("IsAdmin") or 0) == 1:
            return BORROW_LIMITS["admin"]
        return BORROW_LIMITS["user"]

    def _validate_ids(self, student_id, book_id):
        sid = validator.clean(student_id)
        bid = validator.clean(book_id)
        ok, error = validator.validate_student_id(sid)
        if not ok:
            return None, None, error
        ok, error = validator.validate_book_id(bid)
        if not ok:
            return None, None, error
        return sid, bid, ""

    def borrow_book(self, student_id, book_id):
        """Borrow a book. Checks login/identity, registration, duplicates, limits and stock."""
        sid, bid, error = self._validate_ids(student_id, book_id)
        if error:
            return False, error

        current = auth_service.current_user
        if current is None:
            return False, "Please log in before borrowing books."
        if str(current.get("StudentId", "")) != sid and not auth_service.is_admin():
            return False, ("Identity verification failed: you can only borrow books "
                           "under your own student ID.")

        today = date.today()
        try:
            with db_manager.transaction() as conn:
                user = fetch_one(conn, "SELECT StudentId, Name, IsAdmin FROM user WHERE StudentId = ?", (sid,))
                if user is None:
                    raise TransactionAbort("Identity verification failed: this student ID is not registered.")
                book = fetch_one(conn, "SELECT * FROM book WHERE BookId = ?", (bid,))
                if book is None:
                    raise TransactionAbort("Book not found. Please check the book ID.")
                record = fetch_one(
                    conn, "SELECT * FROM user_book WHERE StudentId = ? AND BookId = ?", (sid, bid)
                )
                if record and int(record["BorrowState"] or 0) == 1:
                    raise TransactionAbort(
                        "Duplicate borrow: you already have this book on loan. "
                        "Return it before borrowing it again."
                    )
                active = fetch_one(
                    conn,
                    "SELECT COUNT(*) AS cnt FROM user_book WHERE StudentId = ? AND BorrowState = 1",
                    (sid,),
                )["cnt"]
                limit = self._limit_for(user)
                if active >= limit:
                    raise TransactionAbort(
                        f"Borrowing limit reached: at most {limit} books can be on loan "
                        f"at once ({active} currently borrowed)."
                    )
                own_reservation = bool(record and int(record["BookingState"] or 0) > 0)
                stock = min(int(book["NumStorage"] or 0), int(book["NumCanBorrow"] or 0))
                if stock <= 0:
                    raise TransactionAbort(
                        "Insufficient stock: no copies are available. You can reserve this book instead."
                    )
                other_reservations = int(book["NumBookinged"] or 0) - (1 if own_reservation else 0)
                if stock <= other_reservations:
                    raise TransactionAbort(
                        "All available copies are reserved for users ahead of you in the queue."
                    )

                conn.execute(
                    "UPDATE book SET NumStorage = NumStorage - 1, NumCanBorrow = NumCanBorrow - 1, "
                    "UpdateTime = CURRENT_TIMESTAMP WHERE BookId = ?",
                    (bid,),
                )
                if own_reservation:
                    conn.execute(
                        "UPDATE book SET NumBookinged = NumBookinged - 1 "
                        "WHERE BookId = ? AND NumBookinged > 0",
                        (bid,),
                    )
                if record:
                    conn.execute(
                        "UPDATE user_book SET BorrowTime = ?, ReturnTime = NULL, BorrowState = 1, "
                        "BookingState = 0, UpdateTime = CURRENT_TIMESTAMP "
                        "WHERE StudentId = ? AND BookId = ?",
                        (today.isoformat(), sid, bid),
                    )
                else:
                    conn.execute(
                        "INSERT INTO user_book (StudentId, BookId, BorrowTime, ReturnTime, "
                        "BorrowState, BookingState) VALUES (?, ?, ?, NULL, 1, 0)",
                        (sid, bid, today.isoformat()),
                    )
                if own_reservation:
                    renumber_reservation_queue(conn, bid)
                remaining = stock - 1
                title = book["BookName"]
        except TransactionAbort as exc:
            return False, exc.message
        except DatabaseError:
            return False, "Borrowing failed due to a database error. Please try again."

        due = today + timedelta(days=LOAN_PERIOD_DAYS)
        log_operation("borrow", sid, f"book_id={bid}")
        return True, (f"Borrowing successful! '{title}' is now on loan to you. "
                      f"Due date: {due.isoformat()}. Remaining stock: {remaining}.")

    def return_book(self, student_id, book_id):
        """Return a borrowed book, restore stock and notify the next reservation in the queue."""
        sid, bid, error = self._validate_ids(student_id, book_id)
        if error:
            return False, error
        today = date.today()
        try:
            with db_manager.transaction() as conn:
                record = fetch_one(
                    conn, "SELECT * FROM user_book WHERE StudentId = ? AND BookId = ?", (sid, bid)
                )
                if record is None or int(record["BorrowState"] or 0) != 1:
                    raise TransactionAbort("No active loan of this book was found under your student ID.")
                book = fetch_one(conn, "SELECT BookName FROM book WHERE BookId = ?", (bid,))
                conn.execute(
                    "UPDATE user_book SET ReturnTime = ?, BorrowState = 0, "
                    "UpdateTime = CURRENT_TIMESTAMP WHERE StudentId = ? AND BookId = ?",
                    (today.isoformat(), sid, bid),
                )
                conn.execute(
                    "UPDATE book SET NumStorage = NumStorage + 1, NumCanBorrow = NumCanBorrow + 1, "
                    "UpdateTime = CURRENT_TIMESTAMP WHERE BookId = ?",
                    (bid,),
                )
                next_user = fetch_one(
                    conn,
                    "SELECT StudentId FROM user_book WHERE BookId = ? AND BookingState > 0 "
                    "ORDER BY BookingState LIMIT 1",
                    (bid,),
                )
                title = book["BookName"] if book else bid
                borrow_date = _parse_date(record["BorrowTime"])
        except TransactionAbort as exc:
            return False, exc.message
        except DatabaseError:
            return False, "Return failed due to a database error. Please try again."

        message = f"Return successful! '{title}' has been returned."
        if borrow_date is not None:
            due = borrow_date + timedelta(days=LOAN_PERIOD_DAYS)
            if today > due:
                message += f" It was {(today - due).days} day(s) overdue."
        log_operation("return", sid, f"book_id={bid}")
        if next_user:
            next_id = next_user["StudentId"]
            message += (f" Reservation queue: student {next_id} is first in line "
                        f"and has been notified.")
            log_operation("reservation_notify", next_id, f"book_id={bid} available")
        return True, message

    def reserve_book(self, student_id, book_id):
        """Join the reservation queue for a book that has no copies available."""
        sid, bid, error = self._validate_ids(student_id, book_id)
        if error:
            return False, error
        today = date.today()
        try:
            with db_manager.transaction() as conn:
                user = fetch_one(conn, "SELECT StudentId FROM user WHERE StudentId = ?", (sid,))
                if user is None:
                    raise TransactionAbort("Identity verification failed: this student ID is not registered.")
                book = fetch_one(conn, "SELECT * FROM book WHERE BookId = ?", (bid,))
                if book is None:
                    raise TransactionAbort("Book not found. Please check the book ID.")
                record = fetch_one(
                    conn, "SELECT * FROM user_book WHERE StudentId = ? AND BookId = ?", (sid, bid)
                )
                if record and int(record["BorrowState"] or 0) == 1:
                    raise TransactionAbort("You are currently borrowing this book; no reservation is needed.")
                if record and int(record["BookingState"] or 0) > 0:
                    raise TransactionAbort(
                        f"You already hold position {record['BookingState']} in the queue for this book."
                    )
                stock = min(int(book["NumStorage"] or 0), int(book["NumCanBorrow"] or 0))
                if stock > 0:
                    raise TransactionAbort("Copies are currently available. Please borrow the book directly.")
                loans = fetch_one(
                    conn,
                    "SELECT COUNT(*) AS cnt FROM user_book WHERE BookId = ? AND BorrowState = 1",
                    (bid,),
                )["cnt"]
                total_copies = int(book["NumStorage"] or 0) + int(loans)
                if int(book["NumBookinged"] or 0) >= total_copies:
                    raise TransactionAbort(
                        "The reservation queue is full (the queue can hold at most one entry per copy)."
                    )
                position = int(book["NumBookinged"] or 0) + 1
                conn.execute(
                    "UPDATE book SET NumBookinged = NumBookinged + 1, "
                    "UpdateTime = CURRENT_TIMESTAMP WHERE BookId = ?",
                    (bid,),
                )
                if record:
                    conn.execute(
                        "UPDATE user_book SET BorrowTime = ?, ReturnTime = NULL, BorrowState = 0, "
                        "BookingState = ?, CreateTime = CURRENT_TIMESTAMP, "
                        "UpdateTime = CURRENT_TIMESTAMP WHERE StudentId = ? AND BookId = ?",
                        (today.isoformat(), position, sid, bid),
                    )
                else:
                    conn.execute(
                        "INSERT INTO user_book (StudentId, BookId, BorrowTime, ReturnTime, "
                        "BorrowState, BookingState) VALUES (?, ?, ?, NULL, 0, ?)",
                        (sid, bid, today.isoformat(), position),
                    )
                title = book["BookName"]
        except TransactionAbort as exc:
            return False, exc.message
        except DatabaseError:
            return False, "Reservation failed due to a database error. Please try again."
        log_operation("reserve", sid, f"book_id={bid} queue={position}")
        return True, (f"Reservation successful! You are number {position} in the queue "
                      f"for '{title}'.")

    def _decorate(self, row, today):
        entry = dict(row)
        borrow_date = _parse_date(row.get("BorrowTime"))
        due = borrow_date + timedelta(days=LOAN_PERIOD_DAYS) if borrow_date else None
        entry["DueDate"] = due.isoformat() if due else "-"
        entry["Overdue"] = bool(int(row.get("BorrowState") or 0) == 1 and due and today > due)
        return entry

    def get_user_circulation(self, student_id):
        """Return a user's borrowed items, reservations and past records."""
        sid = validator.clean(student_id)
        result = {"borrowed": [], "reserved": [], "history": []}
        today = date.today()
        rows = db_manager.execute_query(
            "SELECT ub.StudentId, ub.BookId, ub.BorrowTime, ub.ReturnTime, ub.BorrowState, "
            "ub.BookingState, b.BookName, b.Auth FROM user_book ub "
            "JOIN book b ON b.BookId = ub.BookId WHERE ub.StudentId = ? "
            "ORDER BY ub.BorrowTime DESC, ub.BookId",
            (sid,),
        )
        for row in rows:
            entry = self._decorate(row, today)
            if int(row["BorrowState"] or 0) == 1:
                result["borrowed"].append(entry)
            elif int(row["BookingState"] or 0) > 0:
                result["reserved"].append(entry)
            else:
                result["history"].append(entry)
        return result

    def get_active_loans(self, overdue_only=False):
        """All current loans (admin view), optionally only overdue ones."""
        today = date.today()
        rows = db_manager.execute_query(
            "SELECT ub.StudentId, u.Name, ub.BookId, b.BookName, ub.BorrowTime, ub.BorrowState, "
            "ub.BookingState, ub.ReturnTime FROM user_book ub "
            "JOIN user u ON u.StudentId = ub.StudentId "
            "JOIN book b ON b.BookId = ub.BookId "
            "WHERE ub.BorrowState = 1 ORDER BY ub.BorrowTime, ub.BookId"
        )
        entries = [self._decorate(row, today) for row in rows]
        if overdue_only:
            entries = [entry for entry in entries if entry["Overdue"]]
        return entries

    def get_reservation_queue(self, book_id):
        bid = validator.clean(book_id)
        return db_manager.execute_query(
            "SELECT ub.BookingState AS QueuePosition, ub.StudentId, u.Name FROM user_book ub "
            "JOIN user u ON u.StudentId = ub.StudentId "
            "WHERE ub.BookId = ? AND ub.BookingState > 0 ORDER BY ub.BookingState",
            (bid,),
        )


borrow_service = BorrowService()
