"""Circulation service: borrowing, returning, reserving and loan queries."""
from config.settings import MAX_BORROW_LIMIT
from services.circulation_utils import (
    current_actor,
    due_date_str,
    is_overdue,
    refresh_reserved_count,
    renumber_queue,
    today_str,
)
from utils.database import DatabaseError, db_manager
from utils.errors import BusinessError
from utils.logger import log_error, log_operation

READY_CONDITION = "BorrowState = 0 AND BookingState = 0 AND ReturnTime IS NULL"
ACTIVE_RESERVATION_CONDITION = "(BookingState > 0 OR (BorrowState = 0 AND ReturnTime IS NULL))"


def _clean(value):
    return "" if value is None else str(value).strip()


def _available_for(conn, book_id, student_id, can_borrow):
    """Copies a given student may borrow now: free copies minus holds reserved for other readers."""
    ready_total = conn.execute(
        f"SELECT COUNT(*) AS c FROM user_book WHERE BookId = ? AND {READY_CONDITION}", (book_id,)
    ).fetchone()["c"]
    own_ready = conn.execute(
        f"SELECT COUNT(*) AS c FROM user_book WHERE BookId = ? AND StudentId = ? AND {READY_CONDITION}",
        (book_id, student_id),
    ).fetchone()["c"]
    return can_borrow - (ready_total - own_ready)


def _decorate_loan(row):
    row["DueDate"] = due_date_str(row["BorrowTime"]) or "-"
    row["OverdueText"] = "OVERDUE" if is_overdue(row["BorrowTime"]) else "On time"
    return row


class BorrowService:
    def _rows(self, sql, params=()):
        try:
            return db_manager.execute_query(sql, params)
        except DatabaseError:
            return []

    def borrow_book(self, student_id, book_id):
        sid, bid = _clean(student_id), _clean(book_id)
        today = today_str()
        try:
            with db_manager.transaction() as conn:
                if conn.execute("SELECT 1 FROM user WHERE StudentId = ?", (sid,)).fetchone() is None:
                    raise BusinessError("User not found.")
                book = conn.execute(
                    "SELECT BookName, NumStorage, NumCanBorrow FROM book WHERE BookId = ?", (bid,)
                ).fetchone()
                if book is None:
                    raise BusinessError("Book not found.")
                active = conn.execute(
                    "SELECT COUNT(*) AS c FROM user_book WHERE StudentId = ? AND BorrowState = 1", (sid,)
                ).fetchone()["c"]
                if active >= MAX_BORROW_LIMIT:
                    raise BusinessError(
                        f"Borrowing limit reached: you already have {active} book(s) on loan "
                        f"(maximum {MAX_BORROW_LIMIT}). Please return a book first."
                    )
                if _available_for(conn, bid, sid, book["NumCanBorrow"]) <= 0:
                    raise BusinessError(
                        "Insufficient stock: no copies are available right now. You can reserve this book instead."
                    )
                conn.execute(
                    f"DELETE FROM user_book WHERE StudentId = ? AND BookId = ? AND {READY_CONDITION}",
                    (sid, bid),
                )
                conn.execute(
                    "INSERT INTO user_book (StudentId, BookId, BorrowTime, ReturnTime, BorrowState, BookingState) "
                    "VALUES (?, ?, ?, NULL, 1, 0)",
                    (sid, bid, today),
                )
                conn.execute(
                    "UPDATE book SET NumStorage = NumStorage - 1, NumCanBorrow = NumCanBorrow - 1, "
                    "UpdateTime = CURRENT_TIMESTAMP WHERE BookId = ?",
                    (bid,),
                )
                title = book["BookName"]
        except BusinessError as exc:
            return False, str(exc)
        except DatabaseError:
            return False, "Borrowing failed due to a database error. No changes were made."
        log_operation("BORROW", sid, f"book={bid} borrowed {today}")
        return True, (f"Book '{title}' borrowed successfully. Borrow date: {today}. "
                      f"Due date: {due_date_str(today)}.")

    def return_book(self, student_id, book_id):
        sid, bid = _clean(student_id), _clean(book_id)
        today = today_str()
        notified = None
        try:
            with db_manager.transaction() as conn:
                loan = conn.execute(
                    "SELECT RecordId FROM user_book WHERE StudentId = ? AND BookId = ? AND BorrowState = 1 "
                    "ORDER BY BorrowTime, RecordId LIMIT 1",
                    (sid, bid),
                ).fetchone()
                if loan is None:
                    raise BusinessError("No active loan of this book was found for your account.")
                book = conn.execute("SELECT BookName FROM book WHERE BookId = ?", (bid,)).fetchone()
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
                next_reader = conn.execute(
                    "SELECT RecordId, StudentId FROM user_book WHERE BookId = ? AND BookingState > 0 "
                    "ORDER BY BookingState, RecordId LIMIT 1",
                    (bid,),
                ).fetchone()
                if next_reader is not None:
                    conn.execute(
                        "UPDATE user_book SET BookingState = 0, UpdateTime = CURRENT_TIMESTAMP WHERE RecordId = ?",
                        (next_reader["RecordId"],),
                    )
                    notified = next_reader["StudentId"]
                renumber_queue(conn, bid)
                title = book["BookName"] if book else bid
        except BusinessError as exc:
            return False, str(exc)
        except DatabaseError:
            return False, "Return failed due to a database error. No changes were made."
        log_operation("RETURN", sid, f"book={bid} returned {today}")
        message = f"Book '{title}' returned successfully on {today}."
        if notified:
            message += f" The next reader in the queue ({notified}) has been notified that the book is ready."
            log_operation("RESERVATION_NOTIFY", notified, f"book={bid} ready for pickup")
        return True, message

    def reserve_book(self, student_id, book_id):
        sid, bid = _clean(student_id), _clean(book_id)
        today = today_str()
        try:
            with db_manager.transaction() as conn:
                if conn.execute("SELECT 1 FROM user WHERE StudentId = ?", (sid,)).fetchone() is None:
                    raise BusinessError("User not found.")
                book = conn.execute(
                    "SELECT BookName, NumStorage, NumCanBorrow FROM book WHERE BookId = ?", (bid,)
                ).fetchone()
                if book is None:
                    raise BusinessError("Book not found.")
                if _available_for(conn, bid, sid, book["NumCanBorrow"]) > 0:
                    raise BusinessError(
                        "Copies of this book are currently available. Please borrow it instead of reserving."
                    )
                existing = conn.execute(
                    "SELECT BookingState FROM user_book WHERE StudentId = ? AND BookId = ? AND BookingState > 0",
                    (sid, bid),
                ).fetchone()
                if existing is not None:
                    raise BusinessError(
                        f"You are already in the reservation queue for this book "
                        f"(queue number {existing['BookingState']})."
                    )
                queued = conn.execute(
                    "SELECT COUNT(*) AS c FROM user_book WHERE BookId = ? AND BookingState > 0", (bid,)
                ).fetchone()["c"]
                ready = conn.execute(
                    f"SELECT COUNT(*) AS c FROM user_book WHERE BookId = ? AND {READY_CONDITION}", (bid,)
                ).fetchone()["c"]
                on_loan = conn.execute(
                    "SELECT COUNT(*) AS c FROM user_book WHERE BookId = ? AND BorrowState = 1", (bid,)
                ).fetchone()["c"]
                total_copies = book["NumStorage"] + on_loan
                if queued + ready >= total_copies:
                    raise BusinessError("The reservation queue for this book is full.")
                position = queued + 1
                conn.execute(
                    "INSERT INTO user_book (StudentId, BookId, BorrowTime, ReturnTime, BorrowState, BookingState) "
                    "VALUES (?, ?, ?, NULL, 0, ?)",
                    (sid, bid, today, position),
                )
                refresh_reserved_count(conn, bid)
                title = book["BookName"]
        except BusinessError as exc:
            return False, str(exc)
        except DatabaseError:
            return False, "Reservation failed due to a database error. No changes were made."
        log_operation("RESERVE", sid, f"book={bid} queue={position}")
        return True, f"Reservation successful for '{title}'. Your queue number is {position}."

    def cancel_reservation(self, student_id, book_id):
        sid, bid = _clean(student_id), _clean(book_id)
        try:
            with db_manager.transaction() as conn:
                cursor = conn.execute(
                    "DELETE FROM user_book WHERE StudentId = ? AND BookId = ? AND BorrowState = 0 "
                    "AND ReturnTime IS NULL",
                    (sid, bid),
                )
                if cursor.rowcount == 0:
                    raise BusinessError("You have no reservation for this book.")
                renumber_queue(conn, bid)
        except BusinessError as exc:
            return False, str(exc)
        except DatabaseError:
            return False, "Cancellation failed due to a database error."
        log_operation("RESERVE_CANCEL", sid, f"book={bid}")
        return True, "Reservation cancelled successfully."

    def get_active_loans(self, student_id):
        rows = self._rows(
            "SELECT ur.RecordId, ur.BookId, b.BookName, ur.BorrowTime FROM user_book ur "
            "JOIN book b ON b.BookId = ur.BookId "
            "WHERE ur.StudentId = ? AND ur.BorrowState = 1 ORDER BY ur.BorrowTime, ur.RecordId",
            (_clean(student_id),),
        )
        return [_decorate_loan(row) for row in rows]

    def get_loan_history(self, student_id):
        return self._rows(
            "SELECT ur.BookId, b.BookName, ur.BorrowTime, ur.ReturnTime FROM user_book ur "
            "JOIN book b ON b.BookId = ur.BookId "
            "WHERE ur.StudentId = ? AND ur.BorrowState = 0 AND ur.ReturnTime IS NOT NULL "
            "ORDER BY ur.ReturnTime DESC, ur.RecordId DESC",
            (_clean(student_id),),
        )

    def get_reservations(self, student_id):
        rows = self._rows(
            "SELECT ur.BookId, b.BookName, ur.BookingState, ur.BorrowTime FROM user_book ur "
            "JOIN book b ON b.BookId = ur.BookId "
            f"WHERE ur.StudentId = ? AND {ACTIVE_RESERVATION_CONDITION} ORDER BY ur.BookingState, ur.RecordId",
            (_clean(student_id),),
        )
        for row in rows:
            row["Status"] = "Ready for pickup" if row["BookingState"] == 0 else f"Queue number {row['BookingState']}"
        return rows

    def list_all_active_loans(self):
        rows = self._rows(
            "SELECT ur.StudentId, u.Name AS UserName, ur.BookId, b.BookName, ur.BorrowTime "
            "FROM user_book ur JOIN book b ON b.BookId = ur.BookId "
            "JOIN user u ON u.StudentId = ur.StudentId "
            "WHERE ur.BorrowState = 1 ORDER BY ur.BorrowTime, ur.RecordId"
        )
        return [_decorate_loan(row) for row in rows]

    def list_overdue_loans(self):
        return [row for row in self.list_all_active_loans() if row["OverdueText"] == "OVERDUE"]

    def list_queue(self, book_id):
        rows = self._rows(
            "SELECT ur.StudentId, u.Name AS UserName, ur.BookingState, ur.BorrowTime "
            "FROM user_book ur JOIN user u ON u.StudentId = ur.StudentId "
            f"WHERE ur.BookId = ? AND {ACTIVE_RESERVATION_CONDITION} ORDER BY ur.BookingState, ur.RecordId",
            (_clean(book_id),),
        )
        for row in rows:
            row["Status"] = "Ready for pickup" if row["BookingState"] == 0 else f"Queue number {row['BookingState']}"
        return rows


borrow_service = BorrowService()
