"""Circulation service: borrowing, returning, reserving and personal history."""

import datetime

from config.settings import (
    ADMIN_BORROW_LIMIT,
    LOAN_PERIOD_DAYS,
    MAX_COPIES_PER_USER_BOOK,
    REGULAR_BORROW_LIMIT,
)
from services.auth_service import auth_service
from utils.database import DatabaseError, db_manager
from utils.logger import log_operation
from utils.validators import validator

# Reservation rows: BorrowState 0 and ReturnTime NULL.
# Waiting: BookingState > 0 (queue position). Ready: BookingState = 0 (copy held for the user).
PENDING_SQL = "BorrowState = 0 AND ReturnTime IS NULL"
WAITING_SQL = "BorrowState = 0 AND ReturnTime IS NULL AND BookingState > 0"
READY_SQL = "BorrowState = 0 AND ReturnTime IS NULL AND BookingState = 0"


def _today():
    return datetime.date.today().isoformat()


def _due_date(borrow_date):
    return datetime.date.fromisoformat(str(borrow_date)) + datetime.timedelta(days=LOAN_PERIOD_DAYS)


def _scalar(conn, sql, params=()):
    return conn.execute(sql, params).fetchone()[0]


def _one(conn, sql, params=()):
    row = conn.execute(sql, params).fetchone()
    return dict(row) if row is not None else None


def _normalize(student_id, book_id):
    return (student_id or "").strip(), (book_id or "").strip()


class BorrowService:
    """Implements borrowing, returning and reservation business rules."""

    # ----- helpers (all operate on an open transaction connection) -----

    @staticmethod
    def _sync_booking(conn, book_id):
        waiting = _scalar(conn, f"SELECT COUNT(*) FROM user_book WHERE BookId = ? AND {WAITING_SQL}", (book_id,))
        conn.execute("UPDATE book SET NumBookinged = 0 WHERE BookId = ?", (book_id,))
        conn.execute(
            "UPDATE book SET NumBookinged = ? WHERE BookRowId = (SELECT MIN(BookRowId) FROM book WHERE BookId = ?)",
            (waiting, book_id),
        )

    @staticmethod
    def _pick_copy(conn, book_id, preferred_row=None):
        if preferred_row is not None:
            row = _one(
                conn,
                "SELECT * FROM book WHERE BookRowId = ? AND BookId = ? AND NumCanBorrow > 0",
                (preferred_row, book_id),
            )
            if row is not None:
                return row
        return _one(
            conn,
            "SELECT * FROM book WHERE BookId = ? AND NumCanBorrow > 0 ORDER BY NumCanBorrow DESC, BookRowId LIMIT 1",
            (book_id,),
        )

    @staticmethod
    def _take_copy(conn, book_row_id):
        conn.execute(
            "UPDATE book SET NumStorage = NumStorage - 1, NumCanBorrow = NumCanBorrow - 1, "
            "UpdateTime = CURRENT_TIMESTAMP WHERE BookRowId = ?",
            (book_row_id,),
        )

    @staticmethod
    def _give_copy(conn, book_row_id):
        conn.execute(
            "UPDATE book SET NumStorage = NumStorage + 1, NumCanBorrow = NumCanBorrow + 1, "
            "UpdateTime = CURRENT_TIMESTAMP WHERE BookRowId = ?",
            (book_row_id,),
        )

    # ----- public operations -----

    def borrow_book(self, student_id, book_id):
        sid, bid = _normalize(student_id, book_id)
        ok, err = validator.validate_student_id(sid)
        if not ok:
            return False, err
        if not bid:
            return False, "Book ID cannot be empty."
        try:
            with db_manager.transaction() as conn:
                user = _one(conn, "SELECT * FROM user WHERE StudentId = ?", (sid,))
                if user is None:
                    return False, "Student ID is not registered. Borrowing is not allowed."
                rows = conn.execute("SELECT * FROM book WHERE BookId = ? ORDER BY BookRowId", (bid,)).fetchall()
                if not rows:
                    return False, f"Book '{bid}' was not found."
                title = rows[0]["BookName"]

                limit = ADMIN_BORROW_LIMIT if int(user["IsAdmin"] or 0) == 1 else REGULAR_BORROW_LIMIT
                active = conn.execute(
                    "SELECT BookId FROM user_book WHERE StudentId = ? AND BorrowState = 1", (sid,)
                ).fetchall()
                if len(active) >= limit:
                    return False, (f"Borrowing limit reached: at most {limit} books at a time. "
                                   "Please return a book before borrowing another.")
                same_copies = [r for r in active if r["BookId"] == bid]
                if len(same_copies) >= MAX_COPIES_PER_USER_BOOK:
                    return False, (f"This book has already been borrowed by the current user "
                                   f"(maximum {MAX_COPIES_PER_USER_BOOK} copies per user).")

                pending = _one(
                    conn,
                    f"SELECT * FROM user_book WHERE StudentId = ? AND BookId = ? AND {PENDING_SQL} ORDER BY RecordId LIMIT 1",
                    (sid, bid),
                )
                if pending is not None and pending["BookingState"] > 0:
                    return False, (f"You are already in the reservation queue for this book "
                                   f"(position {pending['BookingState']}).")

                if pending is not None:
                    # The user holds a ready reservation: convert it into a loan.
                    copy = self._pick_copy(conn, bid, pending["BookRowId"])
                    if copy is None:
                        return False, "The reserved copy is not available right now. Please try again later."
                    self._take_copy(conn, copy["BookRowId"])
                    conn.execute(
                        "UPDATE user_book SET BorrowState = 1, BookingState = 0, BookRowId = ?, BorrowTime = ?, "
                        "UpdateTime = CURRENT_TIMESTAMP WHERE RecordId = ?",
                        (copy["BookRowId"], _today(), pending["RecordId"]),
                    )
                    borrow_date = _today()
                else:
                    total_stock = _scalar(conn, "SELECT COALESCE(SUM(NumStorage), 0) FROM book WHERE BookId = ?", (bid,))
                    if total_stock == 0:
                        return False, "This book is out of stock (stock is 0) and cannot be borrowed."
                    available = _scalar(conn, "SELECT COALESCE(SUM(NumCanBorrow), 0) FROM book WHERE BookId = ?", (bid,))
                    ready = _scalar(conn, f"SELECT COUNT(*) FROM user_book WHERE BookId = ? AND {READY_SQL}", (bid,))
                    if available - ready <= 0:
                        return False, "Insufficient stock: no copies are available now. You may reserve this book."
                    copy = self._pick_copy(conn, bid)
                    if copy is None:
                        return False, "Insufficient stock: no copies are available now. You may reserve this book."
                    self._take_copy(conn, copy["BookRowId"])
                    borrow_date = _today()
                    conn.execute(
                        "INSERT INTO user_book (StudentId, BookRowId, BookId, BorrowTime, BorrowState, BookingState) "
                        "VALUES (?, ?, ?, ?, 1, 0)",
                        (sid, copy["BookRowId"], bid, borrow_date),
                    )
                due = _due_date(borrow_date).isoformat()
                log_operation("borrow_book", sid, f"borrowed book {bid} (record {copy['BookRowId']})")
                return True, f"Borrow successful: '{title}'. Please return it by {due}."
        except DatabaseError as exc:
            return False, str(exc)

    def return_book(self, student_id, book_id):
        sid, bid = _normalize(student_id, book_id)
        if not bid:
            return False, "Book ID cannot be empty."
        try:
            with db_manager.transaction() as conn:
                loan = _one(
                    conn,
                    "SELECT * FROM user_book WHERE StudentId = ? AND BookId = ? AND BorrowState = 1 "
                    "ORDER BY BorrowTime, RecordId LIMIT 1",
                    (sid, bid),
                )
                if loan is None:
                    return False, "No active loan of this book was found for this student ID."
                conn.execute(
                    "UPDATE user_book SET BorrowState = 0, ReturnTime = ?, UpdateTime = CURRENT_TIMESTAMP "
                    "WHERE RecordId = ?",
                    (_today(), loan["RecordId"]),
                )
                self._give_copy(conn, loan["BookRowId"])
                message = "Return successful. Stock has been updated."
                head = _one(
                    conn,
                    f"SELECT * FROM user_book WHERE BookId = ? AND {WAITING_SQL} "
                    "ORDER BY BookingState, RecordId LIMIT 1",
                    (bid,),
                )
                if head is not None:
                    conn.execute(
                        "UPDATE user_book SET BookingState = 0, BookRowId = ?, UpdateTime = CURRENT_TIMESTAMP "
                        "WHERE RecordId = ?",
                        (loan["BookRowId"], head["RecordId"]),
                    )
                    conn.execute(
                        f"UPDATE user_book SET BookingState = BookingState - 1 WHERE BookId = ? AND {WAITING_SQL}",
                        (bid,),
                    )
                    self._sync_booking(conn, bid)
                    message += (f" Reservation queue: student {head['StudentId']} has been notified "
                                "that the book is ready for borrowing.")
                log_operation("return_book", sid, f"returned book {bid}")
                return True, message
        except DatabaseError as exc:
            return False, str(exc)

    def reserve_book(self, student_id, book_id):
        sid, bid = _normalize(student_id, book_id)
        ok, err = validator.validate_student_id(sid)
        if not ok:
            return False, err
        if not bid:
            return False, "Book ID cannot be empty."
        try:
            with db_manager.transaction() as conn:
                if _one(conn, "SELECT 1 AS x FROM user WHERE StudentId = ?", (sid,)) is None:
                    return False, "Student ID is not registered."
                if _scalar(conn, "SELECT COUNT(*) FROM book WHERE BookId = ?", (bid,)) == 0:
                    return False, f"Book '{bid}' was not found."
                if _one(conn, f"SELECT 1 AS x FROM user_book WHERE StudentId = ? AND BookId = ? AND {PENDING_SQL}",
                        (sid, bid)) is not None:
                    return False, "You already have a reservation for this book."
                available = _scalar(conn, "SELECT COALESCE(SUM(NumCanBorrow), 0) FROM book WHERE BookId = ?", (bid,))
                ready = _scalar(conn, f"SELECT COUNT(*) FROM user_book WHERE BookId = ? AND {READY_SQL}", (bid,))
                if available - ready > 0:
                    return False, "This book is currently available. Please borrow it directly instead of reserving."
                owned = (_scalar(conn, "SELECT COALESCE(SUM(NumStorage), 0) FROM book WHERE BookId = ?", (bid,))
                         + _scalar(conn, "SELECT COUNT(*) FROM user_book WHERE BookId = ? AND BorrowState = 1", (bid,)))
                if owned == 0:
                    return False, "This book has no copies in the library and cannot be reserved."
                pending = _scalar(conn, f"SELECT COUNT(*) FROM user_book WHERE BookId = ? AND {PENDING_SQL}", (bid,))
                if pending >= owned:
                    return False, "The reservation queue is full for this book."
                position = _scalar(conn, f"SELECT COUNT(*) FROM user_book WHERE BookId = ? AND {WAITING_SQL}", (bid,)) + 1
                first_row = _scalar(conn, "SELECT MIN(BookRowId) FROM book WHERE BookId = ?", (bid,))
                conn.execute(
                    "INSERT INTO user_book (StudentId, BookRowId, BookId, BorrowTime, BorrowState, BookingState) "
                    "VALUES (?, ?, ?, ?, 0, ?)",
                    (sid, first_row, bid, _today(), position),
                )
                self._sync_booking(conn, bid)
                log_operation("reserve_book", sid, f"reserved book {bid}, queue number {position}")
                return True, f"Reservation successful. Your queue number is {position}."
        except DatabaseError as exc:
            return False, str(exc)

    def list_active_loans(self):
        return db_manager.execute_query(
            "SELECT ub.StudentId, ub.BookId, COALESCE(b.BookName, '') AS BookName, ub.BorrowTime "
            "FROM user_book ub LEFT JOIN book b ON b.BookRowId = ub.BookRowId "
            "WHERE ub.BorrowState = 1 ORDER BY ub.BorrowTime, ub.RecordId"
        )

    def get_user_history(self, student_id):
        """Return a student's borrowing, returned and reservation records, grouped by category."""
        sid = (student_id or "").strip()
        rows = db_manager.execute_query(
            "SELECT ub.RecordId, ub.BookId, COALESCE(b.BookName, '') AS BookName, ub.BorrowTime, "
            "ub.ReturnTime, ub.BorrowState, ub.BookingState "
            "FROM user_book ub LEFT JOIN book b ON b.BookRowId = ub.BookRowId "
            "WHERE ub.StudentId = ? ORDER BY ub.BorrowTime, ub.RecordId",
            (sid,),
        )
        today = datetime.date.today()
        result = {"borrowing": [], "returned": [], "reserved": []}
        for row in rows:
            item = {
                "BookId": row["BookId"],
                "BookName": row["BookName"],
                "BorrowTime": row["BorrowTime"],
                "DueDate": "",
                "ReturnTime": row["ReturnTime"] or "",
                "Status": "",
            }
            if row["BorrowState"] == 1:
                due = _due_date(row["BorrowTime"])
                item["DueDate"] = due.isoformat()
                item["Status"] = "OVERDUE" if today > due else "BORROWED"
                result["borrowing"].append(item)
            elif row["ReturnTime"]:
                item["Status"] = "RETURNED"
                result["returned"].append(item)
            else:
                item["Status"] = (f"QUEUE #{row['BookingState']}" if row["BookingState"] > 0
                                  else "READY FOR PICKUP")
                result["reserved"].append(item)
        return result


borrow_service = BorrowService()
