"""Circulation service: borrowing, returning, reserving and loan queries."""
import sqlite3

from services.common import (
    ACTIVE_LOAN_SQL,
    ACTIVE_RESERVATION_SQL,
    clean_text,
    current_actor,
    due_date_for,
    is_overdue,
    today_iso,
)
from config.settings import LOAN_LIMIT
from utils.database import TransactionAbort, db_manager
from utils.logger import log_operation

DB_ERROR_MESSAGE = "A database error occurred. The operation was rolled back; please try again."


class BorrowService:
    """Circulation business rules. All state changes run inside transactions."""

    @staticmethod
    def _decorate_loans(rows):
        for row in rows:
            borrow_time = row.get("BorrowTime")
            due = due_date_for(borrow_time)
            row["DueDate"] = due.isoformat() if due else ""
            row["Status"] = "OVERDUE" if is_overdue(borrow_time) else "On loan"
        return rows

    def borrow_book(self, student_id, book_id):
        """Borrow one copy. Returns (bool success, str message)."""
        sid = clean_text(student_id)
        bid = clean_text(book_id)
        if not sid or not bid:
            return False, "Student ID and Book ID are required."
        today = today_iso()
        title = ""
        try:
            with db_manager.transaction() as conn:
                user = conn.execute("SELECT StudentId FROM user WHERE StudentId = ?", (sid,)).fetchone()
                if user is None:
                    raise TransactionAbort(f"User '{sid}' does not exist.")
                book = conn.execute(
                    "SELECT BookName, NumStorage, NumCanBorrow FROM book WHERE BookId = ?", (bid,)
                ).fetchone()
                if book is None:
                    raise TransactionAbort(f"Book '{bid}' does not exist.")
                title = book["BookName"]
                if conn.execute(
                    f"SELECT 1 FROM user_book WHERE StudentId = ? AND BookId = ? AND {ACTIVE_LOAN_SQL}",
                    (sid, bid),
                ).fetchone():
                    raise TransactionAbort("You already have this book on loan. Return it before borrowing again.")
                active = conn.execute(
                    f"SELECT COUNT(*) AS c FROM user_book WHERE StudentId = ? AND {ACTIVE_LOAN_SQL}", (sid,)
                ).fetchone()["c"]
                if active >= LOAN_LIMIT:
                    raise TransactionAbort(
                        f"Borrowing limit reached: you may hold at most {LOAN_LIMIT} books. Return a book first."
                    )
                if book["NumCanBorrow"] <= 0 or book["NumStorage"] <= 0:
                    raise TransactionAbort(
                        f"Insufficient stock for '{title}': no copies are available. You can reserve it instead."
                    )
                cursor = conn.execute(
                    "UPDATE book SET NumStorage = NumStorage - 1, NumCanBorrow = NumCanBorrow - 1, "
                    "UpdateTime = CURRENT_TIMESTAMP WHERE BookId = ? AND NumStorage > 0 AND NumCanBorrow > 0",
                    (bid,),
                )
                if cursor.rowcount != 1:
                    raise TransactionAbort(f"Insufficient stock for '{title}'.")
                conn.execute(
                    "INSERT INTO user_book (StudentId, BookId, BorrowTime, ReturnTime, BorrowState, BookingState) "
                    "VALUES (?, ?, ?, NULL, 1, 0)",
                    (sid, bid, today),
                )
                # Remove a "ready" reservation notice for this book, now fulfilled by the loan.
                conn.execute(
                    "DELETE FROM user_book WHERE StudentId = ? AND BookId = ? AND BorrowState = 0 "
                    "AND BookingState = 0 AND ReturnTime IS NULL",
                    (sid, bid),
                )
        except TransactionAbort as exc:
            return False, str(exc)
        except sqlite3.Error:
            return False, DB_ERROR_MESSAGE
        due = due_date_for(today).isoformat()
        log_operation("borrow book", sid, f"book_id={bid}")
        return True, f"Borrow successful! '{title}' (ID: {bid}) borrowed on {today}, due on {due}."

    def return_book(self, student_id, book_id):
        """Return one copy and hand the book to the next reservation in the queue."""
        sid = clean_text(student_id)
        bid = clean_text(book_id)
        if not sid or not bid:
            return False, "Student ID and Book ID are required."
        today = today_iso()
        notified = None
        title = ""
        try:
            with db_manager.transaction() as conn:
                loan = conn.execute(
                    f"SELECT RecordId FROM user_book WHERE StudentId = ? AND BookId = ? AND {ACTIVE_LOAN_SQL} "
                    "ORDER BY RecordId LIMIT 1",
                    (sid, bid),
                ).fetchone()
                if loan is None:
                    raise TransactionAbort(f"No active loan of book '{bid}' was found for student '{sid}'.")
                book = conn.execute("SELECT BookName, NumBookinged FROM book WHERE BookId = ?", (bid,)).fetchone()
                if book is None:
                    raise TransactionAbort(f"Book '{bid}' does not exist.")
                title = book["BookName"]
                conn.execute(
                    "UPDATE user_book SET BorrowState = 0, ReturnTime = ?, UpdateTime = CURRENT_TIMESTAMP "
                    "WHERE RecordId = ?",
                    (today, loan["RecordId"]),
                )
                conn.execute(
                    "UPDATE book SET NumStorage = NumStorage + 1, NumCanBorrow = NumCanBorrow + 1, "
                    "UpdateTime = CURRENT_TIMESTAMP WHERE BookId = ?",
                    (bid,),
                )
                if book["NumBookinged"] > 0:
                    next_entry = conn.execute(
                        f"SELECT RecordId, StudentId FROM user_book WHERE BookId = ? AND {ACTIVE_RESERVATION_SQL} "
                        "ORDER BY BookingState ASC LIMIT 1",
                        (bid,),
                    ).fetchone()
                    if next_entry is not None:
                        conn.execute(
                            "UPDATE user_book SET BookingState = 0, UpdateTime = CURRENT_TIMESTAMP WHERE RecordId = ?",
                            (next_entry["RecordId"],),
                        )
                        conn.execute(
                            "UPDATE user_book SET BookingState = BookingState - 1 WHERE BookId = ? AND BookingState > 0",
                            (bid,),
                        )
                        conn.execute(
                            "UPDATE book SET NumBookinged = NumBookinged - 1 WHERE BookId = ?", (bid,)
                        )
                        notified = next_entry["StudentId"]
        except TransactionAbort as exc:
            return False, str(exc)
        except sqlite3.Error:
            return False, DB_ERROR_MESSAGE
        message = f"Return successful! '{title}' (ID: {bid}) returned on {today}."
        if notified:
            message += f" The next reservation holder (student {notified}) has been notified."
            log_operation("reservation notified", notified, f"book_id={bid}")
        log_operation("return book", sid, f"book_id={bid}")
        return True, message

    def reserve_book(self, student_id, book_id):
        """Join the reservation queue for a book that is currently out of stock."""
        sid = clean_text(student_id)
        bid = clean_text(book_id)
        if not sid or not bid:
            return False, "Student ID and Book ID are required."
        today = today_iso()
        title = ""
        position = 0
        try:
            with db_manager.transaction() as conn:
                user = conn.execute("SELECT StudentId FROM user WHERE StudentId = ?", (sid,)).fetchone()
                if user is None:
                    raise TransactionAbort(f"User '{sid}' does not exist.")
                book = conn.execute(
                    "SELECT BookName, NumStorage, NumCanBorrow, NumBookinged FROM book WHERE BookId = ?", (bid,)
                ).fetchone()
                if book is None:
                    raise TransactionAbort(f"Book '{bid}' does not exist.")
                title = book["BookName"]
                if conn.execute(
                    f"SELECT 1 FROM user_book WHERE StudentId = ? AND BookId = ? AND {ACTIVE_LOAN_SQL}",
                    (sid, bid),
                ).fetchone():
                    raise TransactionAbort("You currently have this book on loan.")
                existing = conn.execute(
                    f"SELECT BookingState FROM user_book WHERE StudentId = ? AND BookId = ? AND {ACTIVE_RESERVATION_SQL}",
                    (sid, bid),
                ).fetchone()
                if existing is not None:
                    raise TransactionAbort(
                        f"You are already in the reservation queue for this book (position {existing['BookingState']})."
                    )
                if book["NumCanBorrow"] > 0 and book["NumStorage"] > 0:
                    raise TransactionAbort(
                        f"'{title}' is currently available. Please borrow it directly instead of reserving."
                    )
                on_loan = conn.execute(
                    f"SELECT COUNT(*) AS c FROM user_book WHERE BookId = ? AND {ACTIVE_LOAN_SQL}", (bid,)
                ).fetchone()["c"]
                capacity = book["NumStorage"] + on_loan
                if book["NumBookinged"] >= capacity:
                    raise TransactionAbort("The reservation queue is full for this book.")
                position = conn.execute(
                    f"SELECT COALESCE(MAX(BookingState), 0) + 1 AS p FROM user_book "
                    f"WHERE BookId = ? AND {ACTIVE_RESERVATION_SQL}",
                    (bid,),
                ).fetchone()["p"]
                conn.execute(
                    "INSERT INTO user_book (StudentId, BookId, BorrowTime, ReturnTime, BorrowState, BookingState) "
                    "VALUES (?, ?, ?, NULL, 0, ?)",
                    (sid, bid, today, position),
                )
                conn.execute(
                    "UPDATE book SET NumBookinged = NumBookinged + 1, UpdateTime = CURRENT_TIMESTAMP WHERE BookId = ?",
                    (bid,),
                )
        except TransactionAbort as exc:
            return False, str(exc)
        except sqlite3.Error:
            return False, DB_ERROR_MESSAGE
        log_operation("reserve book", sid, f"book_id={bid} queue={position}")
        return True, f"Reservation successful for '{title}' (ID: {bid}). Your queue number is {position}."

    def get_user_records(self, student_id):
        """Current loans, reservation queue, ready notices and returned history for a user."""
        sid = clean_text(student_id)
        empty = {"current": [], "reservations": [], "ready": [], "history": []}
        if not sid:
            return empty
        current = self._decorate_loans(db_manager.execute_query(
            "SELECT ub.BookId, b.BookName, ub.BorrowTime FROM user_book ub "
            "LEFT JOIN book b ON b.BookId = ub.BookId "
            "WHERE ub.StudentId = ? AND ub.BorrowState = 1 ORDER BY ub.BorrowTime, ub.RecordId",
            (sid,),
        ))
        reservations = db_manager.execute_query(
            "SELECT ub.BookingState AS QueuePosition, ub.BookId, b.BookName, ub.BorrowTime AS ReservedOn "
            "FROM user_book ub LEFT JOIN book b ON b.BookId = ub.BookId "
            "WHERE ub.StudentId = ? AND ub.BorrowState = 0 AND ub.BookingState > 0 ORDER BY ub.BookId",
            (sid,),
        )
        ready = db_manager.execute_query(
            "SELECT ub.BookId, b.BookName, ub.BorrowTime AS ReservedOn FROM user_book ub "
            "LEFT JOIN book b ON b.BookId = ub.BookId "
            "WHERE ub.StudentId = ? AND ub.BorrowState = 0 AND ub.BookingState = 0 AND ub.ReturnTime IS NULL "
            "ORDER BY ub.RecordId",
            (sid,),
        )
        history = db_manager.execute_query(
            "SELECT ub.BookId, b.BookName, ub.BorrowTime, ub.ReturnTime FROM user_book ub "
            "LEFT JOIN book b ON b.BookId = ub.BookId "
            "WHERE ub.StudentId = ? AND ub.BorrowState = 0 AND ub.ReturnTime IS NOT NULL "
            "ORDER BY ub.ReturnTime DESC, ub.RecordId DESC",
            (sid,),
        )
        return {"current": current, "reservations": reservations, "ready": ready, "history": history}

    def get_active_loans(self, book_id=None):
        """All active loans (optionally for one book) with due date and status."""
        sql = (
            "SELECT ub.RecordId, ub.StudentId, u.Name, ub.BookId, b.BookName, ub.BorrowTime "
            "FROM user_book ub LEFT JOIN user u ON u.StudentId = ub.StudentId "
            "LEFT JOIN book b ON b.BookId = ub.BookId WHERE ub.BorrowState = 1"
        )
        params = []
        bid = clean_text(book_id)
        if bid:
            sql += " AND ub.BookId = ?"
            params.append(bid)
        sql += " ORDER BY ub.BorrowTime, ub.RecordId"
        return self._decorate_loans(db_manager.execute_query(sql, tuple(params)))

    def get_overdue_loans(self):
        return [row for row in self.get_active_loans() if row["Status"] == "OVERDUE"]

    def get_reservation_queue(self, book_id):
        bid = clean_text(book_id)
        if not bid:
            return []
        return db_manager.execute_query(
            "SELECT ub.BookingState AS QueuePosition, ub.StudentId, u.Name, ub.BookId, b.BookName, "
            "ub.BorrowTime AS ReservedOn FROM user_book ub "
            "LEFT JOIN user u ON u.StudentId = ub.StudentId LEFT JOIN book b ON b.BookId = ub.BookId "
            "WHERE ub.BookId = ? AND ub.BorrowState = 0 AND ub.BookingState > 0 ORDER BY ub.BookingState",
            (bid,),
        )

    def get_book_status(self, book_id):
        """Book details with its circulation status. Returns None if the book does not exist."""
        bid = clean_text(book_id)
        if not bid:
            return None
        rows = db_manager.execute_query("SELECT * FROM book WHERE BookId = ?", (bid,))
        if not rows:
            return None
        book = rows[0]
        loans = self.get_active_loans(bid)
        queue = self.get_reservation_queue(bid)
        return {
            "book": book,
            "loans": loans,
            "reservations": queue,
            "total_copies": int(book["NumStorage"]) + len(loans),
        }


borrow_service = BorrowService()
