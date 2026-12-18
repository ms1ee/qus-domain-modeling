"""Circulation service: borrowing, returning and personal circulation queries."""
from __future__ import annotations

from datetime import date, timedelta

from config.settings import MAX_BORROW_LIMIT, LOAN_PERIOD_DAYS
from services.auth_service import auth_service
from utils.database import db_manager, fetch_one, DB_ERRORS, DatabaseError
from utils.logger import log_error, log_operation, log_system_event
from utils.validators import validator, clean_text


def _due_date(borrow_time: str) -> str:
    return (date.fromisoformat(borrow_time) + timedelta(days=LOAN_PERIOD_DAYS)).isoformat()


def _is_overdue(borrow_time: str) -> bool:
    return date.today() > date.fromisoformat(borrow_time) + timedelta(days=LOAN_PERIOD_DAYS)


def _format_row(row) -> dict:
    item = dict(row)
    if int(row.get("BorrowState") or 0) == 1:
        item["due_date"] = _due_date(row["BorrowTime"])
        item["overdue"] = _is_overdue(row["BorrowTime"])
    else:
        item["due_date"] = None
        item["overdue"] = False
    return item


def _validate_ids(student_id, book_id):
    ok, error = validator.validate_student_id(student_id)
    if not ok:
        return False, error
    return validator.validate_book_id(book_id)


class BorrowService:
    def borrow_book(self, student_id, book_id):
        """Borrow a book. Returns (success, message)."""
        if auth_service.current_user is None:
            return False, "Please log in before borrowing books."
        student_id = clean_text(student_id)
        book_id = clean_text(book_id)
        ok, error = _validate_ids(student_id, book_id)
        if not ok:
            return False, error
        today = date.today().isoformat()
        try:
            with db_manager.transaction() as conn:
                if fetch_one(conn, "SELECT StudentId FROM user WHERE StudentId = ?", (student_id,)) is None:
                    return False, "Student ID not found. Please register first."
                book = fetch_one(conn, "SELECT * FROM book WHERE BookId = ?", (book_id,))
                if book is None:
                    return False, "Book ID not found."
                if fetch_one(conn, "SELECT RecordId FROM user_book WHERE StudentId = ? AND BookId = ? "
                                   "AND BorrowState = 1", (student_id, book_id)):
                    return False, "You already have this book on loan."
                loans = fetch_one(conn, "SELECT COUNT(*) AS cnt FROM user_book WHERE StudentId = ? "
                                        "AND BorrowState = 1", (student_id,))
                if int(loans["cnt"]) >= MAX_BORROW_LIMIT:
                    return False, (f"Borrowing limit exceeded: you have reached the maximum of "
                                   f"{MAX_BORROW_LIMIT} books you may borrow at once. "
                                   "Return a book before borrowing another (limit reached).")
                reservation = fetch_one(conn, "SELECT RecordId, BookingState FROM user_book WHERE StudentId = ? "
                                              "AND BookId = ? AND BorrowState = 0 AND BookingState > 0",
                                        (student_id, book_id))
                available = int(book["NumCanBorrow"] or 0)
                if reservation is not None:
                    ahead = int(reservation["BookingState"]) - 1
                else:
                    ahead = int(book["NumBookinged"] or 0)
                if available <= ahead:
                    return False, ("Insufficient stock: no copies are available for you right now. "
                                   "You may reserve the book instead.")
                if reservation is not None:
                    conn.execute("DELETE FROM user_book WHERE RecordId = ?", (reservation["RecordId"],))
                    conn.execute("UPDATE user_book SET BookingState = BookingState - 1 "
                                 "WHERE BookId = ? AND BorrowState = 0 AND BookingState > ?",
                                 (book_id, reservation["BookingState"]))
                    conn.execute("UPDATE book SET NumBookinged = MAX(NumBookinged - 1, 0) WHERE BookId = ?",
                                 (book_id,))
                cur = conn.execute(
                    "UPDATE book SET NumStorage = NumStorage - 1, NumCanBorrow = NumCanBorrow - 1 "
                    "WHERE BookId = ? AND NumStorage > 0 AND NumCanBorrow > 0", (book_id,))
                if cur.rowcount != 1:
                    raise DatabaseError("stock update did not apply")
                conn.execute(
                    "INSERT INTO user_book (StudentId, BookId, BorrowTime, ReturnTime, BorrowState, BookingState) "
                    "VALUES (?, ?, ?, NULL, 1, 0)", (student_id, book_id, today))
        except DB_ERRORS as exc:
            log_error("borrow", f"{student_id} {book_id}: {exc}")
            return False, "Borrowing failed because of a database error. Please try again."
        log_operation("borrow", student_id, f"book {book_id}")
        return True, (f"Book borrowed successfully. Borrow date: {today}, "
                      f"due date: {_due_date(today)} ({LOAN_PERIOD_DAYS} days).")

    def return_book(self, student_id, book_id):
        """Return a borrowed book and process the reservation queue. Returns (success, message)."""
        student_id = clean_text(student_id)
        book_id = clean_text(book_id)
        ok, error = _validate_ids(student_id, book_id)
        if not ok:
            return False, error
        notice = ""
        extra = ""
        try:
            with db_manager.transaction() as conn:
                loan = fetch_one(conn, "SELECT * FROM user_book WHERE StudentId = ? AND BookId = ? "
                                       "AND BorrowState = 1 ORDER BY RecordId LIMIT 1", (student_id, book_id))
                if loan is None:
                    return False, "No active loan found for this student and book."
                today = date.today()
                due = date.fromisoformat(loan["BorrowTime"]) + timedelta(days=LOAN_PERIOD_DAYS)
                late_days = (today - due).days
                conn.execute("UPDATE user_book SET BorrowState = 0, ReturnTime = ? WHERE RecordId = ?",
                             (today.isoformat(), loan["RecordId"]))
                cur = conn.execute("UPDATE book SET NumStorage = NumStorage + 1, NumCanBorrow = NumCanBorrow + 1 "
                                   "WHERE BookId = ?", (book_id,))
                if cur.rowcount != 1:
                    raise DatabaseError("book not found during return")
                head = fetch_one(conn, "SELECT StudentId, BookingState FROM user_book WHERE BookId = ? "
                                       "AND BorrowState = 0 AND BookingState > 0 ORDER BY BookingState LIMIT 1",
                                 (book_id,))
                if head is not None:
                    notice = (f" Reader {head['StudentId']} (queue position {head['BookingState']}) "
                              "has been notified that the book is available.")
                if late_days > 0:
                    extra = f" The book was {late_days} day(s) overdue."
        except DB_ERRORS as exc:
            log_error("return", f"{student_id} {book_id}: {exc}")
            return False, "Return failed because of a database error. Please try again."
        if notice:
            log_system_event("reservation_notice", f"book {book_id}:{notice.strip()}")
        log_operation("return", student_id, f"book {book_id}")
        return True, f"Book returned successfully. Return date: {date.today().isoformat()}.{extra}{notice}"

    def get_user_circulation(self, student_id) -> dict:
        """Return the user's borrowing, reservation and history records."""
        student_id = clean_text(student_id)
        rows = db_manager.execute_query(
            "SELECT ub.*, b.BookName AS BookName FROM user_book ub "
            "JOIN book b ON b.BookId = ub.BookId WHERE ub.StudentId = ? ORDER BY ub.RecordId DESC",
            (student_id,),
        )
        result = {"borrowing": [], "reservations": [], "history": []}
        for row in rows:
            item = _format_row(row)
            if int(row.get("BorrowState") or 0) == 1:
                result["borrowing"].append(item)
            elif int(row.get("BookingState") or 0) > 0:
                result["reservations"].append(item)
            else:
                result["history"].append(item)
        return result

    def get_all_active_loans(self) -> list:
        rows = db_manager.execute_query(
            "SELECT ub.RecordId AS RecordId, ub.StudentId AS StudentId, u.Name AS UserName, "
            "ub.BookId AS BookId, b.BookName AS BookName, ub.BorrowTime AS BorrowTime, "
            "ub.BorrowState AS BorrowState, ub.BookingState AS BookingState "
            "FROM user_book ub JOIN user u ON u.StudentId = ub.StudentId "
            "JOIN book b ON b.BookId = ub.BookId WHERE ub.BorrowState = 1 ORDER BY ub.BorrowTime"
        )
        return [_format_row(r) for r in rows]

    def count_active_loans(self) -> int:
        rows = db_manager.execute_query("SELECT COUNT(*) AS cnt FROM user_book WHERE BorrowState = 1")
        return int(rows[0]["cnt"]) if rows else 0


borrow_service = BorrowService()
