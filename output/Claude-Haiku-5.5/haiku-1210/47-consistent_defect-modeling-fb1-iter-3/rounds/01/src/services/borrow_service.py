"""Circulation service: borrowing, returning, reservations and personal records."""
import datetime
import sqlite3

from config.settings import LOAN_PERIOD_DAYS, MAX_BORROW_ADMIN, MAX_BORROW_USER, MAX_COPIES_PER_BOOK
from utils.database import db_manager
from utils.logger import log_error, log_operation
from utils.validators import validator


def _today() -> datetime.date:
    return datetime.date.today()


def compute_due_date(borrow_date: str) -> str:
    """Return the due date (ISO string) for a loan starting on borrow_date (YYYY-MM-DD)."""
    start = datetime.date.fromisoformat(str(borrow_date))
    return (start + datetime.timedelta(days=LOAN_PERIOD_DAYS)).isoformat()


class BorrowService:
    """Circulation business rules. All state changes run inside a database transaction."""

    @staticmethod
    def _check_ids(student_id, book_id):
        ok, msg = validator.validate_student_id(student_id)
        if not ok:
            return False, None, None, msg
        if book_id is None or str(book_id).strip() == "":
            return False, None, None, "Book ID cannot be empty."
        return True, str(student_id).strip(), str(book_id).strip(), ""

    @staticmethod
    def _fetch_user(conn, sid):
        row = conn.execute("SELECT * FROM user WHERE StudentId = ?", (sid,)).fetchone()
        return dict(row) if row else None

    @staticmethod
    def _fetch_book(conn, bid):
        row = conn.execute("SELECT * FROM book WHERE BookId = ?", (bid,)).fetchone()
        return dict(row) if row else None

    @staticmethod
    def _count_active(conn, sid, bid=None):
        if bid is None:
            return conn.execute(
                "SELECT COUNT(*) FROM user_book WHERE StudentId = ? AND BorrowState = 1", (sid,)
            ).fetchone()[0]
        return conn.execute(
            "SELECT COUNT(*) FROM user_book WHERE StudentId = ? AND BookId = ? AND BorrowState = 1",
            (sid, bid),
        ).fetchone()[0]

    def borrow_book(self, student_id, book_id):
        ok, sid, bid, msg = self._check_ids(student_id, book_id)
        if not ok:
            return False, msg
        today = _today().isoformat()
        try:
            with db_manager.transaction() as conn:
                user = self._fetch_user(conn, sid)
                if user is None:
                    return False, "Student ID is not registered."
                book = self._fetch_book(conn, bid)
                if book is None:
                    return False, "Book not found."
                pending = conn.execute(
                    "SELECT COUNT(*) FROM user_book WHERE StudentId = ? AND BookId = ? AND BookingState > 0",
                    (sid, bid),
                ).fetchone()[0]
                if pending:
                    return False, "You already have a reservation queued for this book; wait until it is assigned to you."
                if book["NumCanBorrow"] <= 0:
                    return False, "Insufficient stock: this book has no available copies. You may reserve it instead."
                same_book = self._count_active(conn, sid, bid)
                if same_book >= MAX_COPIES_PER_BOOK:
                    return False, (f"This book is already borrowed by you ({same_book} copies). "
                                   f"The maximum is {MAX_COPIES_PER_BOOK} copies per book.")
                limit = MAX_BORROW_ADMIN if int(user["IsAdmin"] or 0) == 1 else MAX_BORROW_USER
                if self._count_active(conn, sid) >= limit:
                    return False, f"Borrowing limit reached: you may hold at most {limit} books at a time."
                conn.execute(
                    "UPDATE book SET NumCanBorrow = NumCanBorrow - 1, UpdateTime = CURRENT_TIMESTAMP WHERE BookId = ?",
                    (bid,),
                )
                conn.execute(
                    "INSERT INTO user_book (StudentId, BookId, BorrowTime, ReturnTime, BorrowState, BookingState) "
                    "VALUES (?, ?, ?, NULL, 1, 0)",
                    (sid, bid, today),
                )
                title = book["BookName"]
                remaining = book["NumCanBorrow"] - 1
        except sqlite3.Error as exc:
            log_error("BORROW", str(exc))
            return False, "Borrowing failed because of a database error. Please try again."
        log_operation("BOOK_BORROW", sid, f"borrowed book {bid}")
        return True, (f"Borrow successful! '{title}' borrowed on {today}, due {compute_due_date(today)}. "
                      f"Copies left on shelf: {remaining}.")

    def return_book(self, student_id, book_id):
        ok, sid, bid, msg = self._check_ids(student_id, book_id)
        if not ok:
            return False, msg
        today = _today().isoformat()
        notice = ""
        try:
            with db_manager.transaction() as conn:
                if self._fetch_user(conn, sid) is None:
                    return False, "Student ID is not registered."
                if self._fetch_book(conn, bid) is None:
                    return False, "Book not found."
                loan = conn.execute(
                    "SELECT RecordId FROM user_book WHERE StudentId = ? AND BookId = ? AND BorrowState = 1 "
                    "ORDER BY BorrowTime, RecordId LIMIT 1",
                    (sid, bid),
                ).fetchone()
                if loan is None:
                    return False, "No active loan of this book was found for this student ID."
                conn.execute(
                    "UPDATE user_book SET BorrowState = 0, ReturnTime = ?, UpdateTime = CURRENT_TIMESTAMP "
                    "WHERE RecordId = ?",
                    (today, loan["RecordId"]),
                )
                nxt = conn.execute(
                    "SELECT RecordId, StudentId FROM user_book WHERE BookId = ? AND BookingState > 0 "
                    "ORDER BY BookingState, RecordId LIMIT 1",
                    (bid,),
                ).fetchone()
                if nxt is not None:
                    conn.execute(
                        "UPDATE user_book SET BorrowState = 1, BookingState = 0, BorrowTime = ?, ReturnTime = NULL, "
                        "UpdateTime = CURRENT_TIMESTAMP WHERE RecordId = ?",
                        (today, nxt["RecordId"]),
                    )
                    conn.execute(
                        "UPDATE user_book SET BookingState = BookingState - 1 WHERE BookId = ? AND BookingState > 0",
                        (bid,),
                    )
                    conn.execute(
                        "UPDATE book SET NumBookinged = NumBookinged - 1, UpdateTime = CURRENT_TIMESTAMP WHERE BookId = ?",
                        (bid,),
                    )
                    notice = f" The copy was assigned to the next reserver (student {nxt['StudentId']}) in the queue."
                    log_operation("RESERVATION_NOTIFY", nxt["StudentId"], f"book {bid} is now on loan to you")
                else:
                    conn.execute(
                        "UPDATE book SET NumCanBorrow = MIN(NumCanBorrow + 1, NumStorage), "
                        "UpdateTime = CURRENT_TIMESTAMP WHERE BookId = ?",
                        (bid,),
                    )
        except sqlite3.Error as exc:
            log_error("RETURN", str(exc))
            return False, "Return failed because of a database error. Please try again."
        log_operation("BOOK_RETURN", sid, f"returned book {bid}")
        return True, f"Return successful. Return date: {today}.{notice}"

    def reserve_book(self, student_id, book_id):
        ok, sid, bid, msg = self._check_ids(student_id, book_id)
        if not ok:
            return False, msg
        today = _today().isoformat()
        try:
            with db_manager.transaction() as conn:
                if self._fetch_user(conn, sid) is None:
                    return False, "Student ID is not registered."
                book = self._fetch_book(conn, bid)
                if book is None:
                    return False, "Book not found."
                if book["NumCanBorrow"] > 0:
                    return False, "This book is currently available; please borrow it directly."
                if book["NumStorage"] <= 0:
                    return False, "This book has no copies in stock, so it cannot be reserved."
                existing = conn.execute(
                    "SELECT COUNT(*) FROM user_book WHERE StudentId = ? AND BookId = ? "
                    "AND (BorrowState = 1 OR BookingState > 0)",
                    (sid, bid),
                ).fetchone()[0]
                if existing:
                    return False, "You already have an active loan or a reservation for this book."
                if book["NumBookinged"] >= book["NumStorage"]:
                    return False, "The reservation queue for this book is full."
                position = book["NumBookinged"] + 1
                conn.execute(
                    "INSERT INTO user_book (StudentId, BookId, BorrowTime, ReturnTime, BorrowState, BookingState) "
                    "VALUES (?, ?, ?, NULL, 0, ?)",
                    (sid, bid, today, position),
                )
                conn.execute(
                    "UPDATE book SET NumBookinged = NumBookinged + 1, UpdateTime = CURRENT_TIMESTAMP WHERE BookId = ?",
                    (bid,),
                )
                title = book["BookName"]
        except sqlite3.Error as exc:
            log_error("RESERVE", str(exc))
            return False, "Reservation failed because of a database error. Please try again."
        log_operation("BOOK_RESERVE", sid, f"reserved book {bid} at queue position {position}")
        return True, f"Reservation successful! Your queue number for '{title}' is {position}."

    def get_user_records(self, student_id):
        """Return {'borrowed': [...], 'reservations': [...], 'history': [...]} for a student."""
        sid = str(student_id or "").strip()
        rows = db_manager.execute_query(
            "SELECT ub.RecordId, ub.BookId, ub.BorrowTime, ub.ReturnTime, ub.BorrowState, ub.BookingState, "
            "b.BookName FROM user_book ub LEFT JOIN book b ON ub.BookId = b.BookId "
            "WHERE ub.StudentId = ? ORDER BY ub.BorrowTime, ub.RecordId",
            (sid,),
        )
        borrowed, reservations, history = [], [], []
        today = _today()
        for row in rows:
            if row["BookingState"] and row["BookingState"] > 0:
                reservations.append(row)
            elif row["BorrowState"] == 1:
                due = compute_due_date(row["BorrowTime"])
                row["DueDate"] = due
                row["Overdue"] = today > datetime.date.fromisoformat(due)
                borrowed.append(row)
            else:
                history.append(row)
        return {"borrowed": borrowed, "reservations": reservations, "history": history}

    def get_all_active_loans(self):
        return db_manager.execute_query(
            "SELECT ub.StudentId, u.Name AS UserName, ub.BookId, b.BookName, ub.BorrowTime "
            "FROM user_book ub JOIN book b ON b.BookId = ub.BookId "
            "LEFT JOIN user u ON u.StudentId = ub.StudentId "
            "WHERE ub.BorrowState = 1 ORDER BY ub.BorrowTime, ub.StudentId"
        )


borrow_service = BorrowService()
