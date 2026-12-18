"""Circulation: borrowing, returning, reservations and circulation queries."""
from __future__ import annotations

from datetime import date, timedelta
from typing import Any

from config.settings import (
    LOAN_PERIOD_DAYS,
    MAX_BORROW_ADMIN,
    MAX_BORROW_REGULAR,
    MAX_SAME_BOOK_BORROW,
)
from models.book import Book
from models.circulation import CirculationRecord
from services.auth_service import auth_service
from services.book_service import book_service
from utils.database import BusinessRuleError, DatabaseError, GENERIC_DB_ERROR, db_manager
from utils.logger import log_operation, log_system_event
from utils.validators import validator

_RECORD_SQL = (
    "SELECT u.RecordId, u.StudentId, u.BookId, u.BorrowTime, u.ReturnTime, u.BorrowState, "
    "u.BookingState, u.CreateTime, u.UpdateTime, b.BookName AS BookName "
    "FROM user_book u LEFT JOIN book b ON b.BookId = u.BookId"
)


class BorrowService:
    """Implements the circulation business rules inside transactions."""

    def _validate_ids(self, student_id: str, book_id: str) -> str | None:
        ok, msg = validator.validate_student_id(student_id)
        if not ok:
            return msg
        ok, msg = validator.validate_book_id(book_id)
        if not ok:
            return msg
        return None

    def _remove_reservation(self, tx, book_id: str, reservation: dict[str, Any]) -> None:
        """Consume a reservation of the borrowing user and close the gap in the queue."""
        tx.update("DELETE FROM user_book WHERE RecordId = ?", (reservation["RecordId"],))
        tx.update(
            "UPDATE user_book SET BookingState = BookingState - 1, UpdateTime = CURRENT_TIMESTAMP "
            "WHERE BookId = ? AND BookingState > ?",
            (book_id, reservation["BookingState"]),
        )
        tx.update(
            "UPDATE book SET NumBookinged = MAX(NumBookinged - 1, 0), UpdateTime = CURRENT_TIMESTAMP "
            "WHERE BookId = ?",
            (book_id,),
        )

    def borrow_book(self, student_id: str, book_id: str) -> tuple[bool, str]:
        student_id = (student_id or "").strip()
        book_id = (book_id or "").strip()
        error = self._validate_ids(student_id, book_id)
        if error:
            return False, error
        today = date.today()
        try:
            with db_manager.transaction() as tx:
                user = tx.one("SELECT StudentId, IsAdmin FROM user WHERE StudentId = ?", (student_id,))
                if user is None:
                    raise BusinessRuleError("Student ID not found. Please register first.")
                book = tx.one("SELECT BookId, BookName, NumCanBorrow FROM book WHERE BookId = ?", (book_id,))
                if book is None:
                    raise BusinessRuleError("Book ID not found.")
                title = book["BookName"]
                if book["NumCanBorrow"] <= 0:
                    raise BusinessRuleError(
                        f"Insufficient stock: '{title}' is out of stock. You may reserve it instead.")
                same = tx.one(
                    "SELECT COUNT(*) AS c FROM user_book WHERE StudentId = ? AND BookId = ? AND BorrowState = 1",
                    (student_id, book_id),
                )["c"]
                if same >= MAX_SAME_BOOK_BORROW:
                    raise BusinessRuleError(
                        f"Duplicate borrowing: you have already borrowed '{title}' {same} time(s). "
                        f"The maximum is {MAX_SAME_BOOK_BORROW} copies per user.")
                active = tx.one(
                    "SELECT COUNT(*) AS c FROM user_book WHERE StudentId = ? AND BorrowState = 1",
                    (student_id,),
                )["c"]
                limit = MAX_BORROW_ADMIN if int(user["IsAdmin"] or 0) == 1 else MAX_BORROW_REGULAR
                if active >= limit:
                    raise BusinessRuleError(
                        f"Borrowing limit reached: you may hold at most {limit} books. Return a book first.")
                reservation = tx.one(
                    "SELECT RecordId, BookingState FROM user_book WHERE StudentId = ? AND BookId = ? "
                    "AND BookingState > 0 ORDER BY BookingState LIMIT 1",
                    (student_id, book_id),
                )
                if reservation is not None:
                    self._remove_reservation(tx, book_id, reservation)
                changed = tx.update(
                    "UPDATE book SET NumCanBorrow = NumCanBorrow - 1, UpdateTime = CURRENT_TIMESTAMP "
                    "WHERE BookId = ? AND NumCanBorrow > 0",
                    (book_id,),
                )
                if changed != 1:
                    raise BusinessRuleError(f"Insufficient stock: '{title}' is out of stock.")
                tx.update(
                    "INSERT INTO user_book (StudentId, BookId, BorrowTime, ReturnTime, BorrowState, BookingState) "
                    "VALUES (?, ?, ?, NULL, 1, 0)",
                    (student_id, book_id, today.isoformat()),
                )
        except (BusinessRuleError, DatabaseError) as exc:
            return False, str(exc)
        due = today + timedelta(days=LOAN_PERIOD_DAYS)
        log_operation("BORROW", student_id, f"borrowed book {book_id} ('{title}')")
        return True, (f"Borrow successful! '{title}' (ID: {book_id}) borrowed on {today.isoformat()}. "
                      f"Please return it by {due.isoformat()}.")

    def return_book(self, student_id: str, book_id: str) -> tuple[bool, str]:
        student_id = (student_id or "").strip()
        book_id = (book_id or "").strip()
        error = self._validate_ids(student_id, book_id)
        if error:
            return False, error
        today = date.today()
        try:
            with db_manager.transaction() as tx:
                loan = tx.one(
                    "SELECT RecordId, BorrowTime FROM user_book WHERE StudentId = ? AND BookId = ? "
                    "AND BorrowState = 1 ORDER BY BorrowTime, RecordId LIMIT 1",
                    (student_id, book_id),
                )
                if loan is None:
                    raise BusinessRuleError("No active loan of this book was found for this student ID.")
                borrowed_on = date.fromisoformat(str(loan["BorrowTime"])[:10])
                if today < borrowed_on:
                    raise BusinessRuleError("Return date cannot be earlier than the borrow date.")
                tx.update(
                    "UPDATE user_book SET BorrowState = 0, ReturnTime = ?, UpdateTime = CURRENT_TIMESTAMP "
                    "WHERE RecordId = ?",
                    (today.isoformat(), loan["RecordId"]),
                )
                tx.update(
                    "UPDATE book SET NumCanBorrow = MIN(NumCanBorrow + 1, NumStorage), "
                    "UpdateTime = CURRENT_TIMESTAMP WHERE BookId = ?",
                    (book_id,),
                )
                book = tx.one("SELECT BookName FROM book WHERE BookId = ?", (book_id,))
                title = book["BookName"] if book else book_id
                next_reserver = tx.one(
                    "SELECT StudentId FROM user_book WHERE BookId = ? AND BookingState = 1 AND BorrowState = 0",
                    (book_id,),
                )
        except (BusinessRuleError, DatabaseError) as exc:
            return False, str(exc)
        overdue_days = (today - borrowed_on).days - LOAN_PERIOD_DAYS
        message = f"Return successful! '{title}' (ID: {book_id}) returned on {today.isoformat()}."
        if overdue_days > 0:
            message += f" Note: the book was returned {overdue_days} day(s) overdue."
        if next_reserver:
            message += f" Reservation notice: student {next_reserver['StudentId']} is first in the queue."
            log_system_event("RESERVATION_NOTICE",
                             f"book {book_id} available; notify student {next_reserver['StudentId']}")
        log_operation("RETURN", student_id, f"returned book {book_id}")
        return True, message

    def reserve_book(self, student_id: str, book_id: str) -> tuple[bool, str]:
        student_id = (student_id or "").strip()
        book_id = (book_id or "").strip()
        error = self._validate_ids(student_id, book_id)
        if error:
            return False, error
        try:
            with db_manager.transaction() as tx:
                user = tx.one("SELECT StudentId FROM user WHERE StudentId = ?", (student_id,))
                if user is None:
                    raise BusinessRuleError("Student ID not found. Please register first.")
                book = tx.one(
                    "SELECT BookName, NumStorage, NumCanBorrow, NumBookinged FROM book WHERE BookId = ?",
                    (book_id,),
                )
                if book is None:
                    raise BusinessRuleError("Book ID not found.")
                title = book["BookName"]
                if book["NumCanBorrow"] > 0:
                    raise BusinessRuleError(
                        f"'{title}' is currently available. Please borrow it directly instead of reserving.")
                existing = tx.one(
                    "SELECT COUNT(*) AS c FROM user_book WHERE StudentId = ? AND BookId = ? AND BookingState > 0",
                    (student_id, book_id),
                )["c"]
                if existing > 0:
                    raise BusinessRuleError(f"You already have a reservation for '{title}'.")
                if book["NumBookinged"] >= book["NumStorage"]:
                    raise BusinessRuleError(
                        f"The reservation queue for '{title}' is full (maximum equals the stock quantity).")
                queue_number = int(book["NumBookinged"]) + 1
                tx.update(
                    "INSERT INTO user_book (StudentId, BookId, BorrowTime, ReturnTime, BorrowState, BookingState) "
                    "VALUES (?, ?, ?, NULL, 0, ?)",
                    (student_id, book_id, date.today().isoformat(), queue_number),
                )
                tx.update(
                    "UPDATE book SET NumBookinged = NumBookinged + 1, UpdateTime = CURRENT_TIMESTAMP "
                    "WHERE BookId = ?",
                    (book_id,),
                )
        except (BusinessRuleError, DatabaseError) as exc:
            return False, str(exc)
        log_operation("RESERVE", student_id, f"reserved book {book_id}, queue #{queue_number}")
        return True, f"Reservation successful for '{title}'! Your queue number is {queue_number}."

    def get_user_loans(self, student_id: str) -> dict[str, list[CirculationRecord]] | None:
        """Return the user's borrowed items, reservations and past records."""
        try:
            rows = db_manager.execute_query(
                _RECORD_SQL + " WHERE u.StudentId = ? ORDER BY u.BorrowTime DESC, u.RecordId DESC",
                (student_id,),
            )
        except DatabaseError:
            return None
        result: dict[str, list[CirculationRecord]] = {"borrowed": [], "reserved": [], "history": []}
        for row in rows:
            record = CirculationRecord.from_row(row)
            if record.bookingState > 0:
                result["reserved"].append(record)
            elif record.borrowState:
                result["borrowed"].append(record)
            else:
                result["history"].append(record)
        return result

    def list_active_loans(self) -> list[CirculationRecord]:
        try:
            rows = db_manager.execute_query(_RECORD_SQL + " WHERE u.BorrowState = 1 ORDER BY u.BorrowTime, u.RecordId")
        except DatabaseError:
            return []
        return [CirculationRecord.from_row(row) for row in rows]

    def list_reservations(self) -> list[CirculationRecord]:
        try:
            rows = db_manager.execute_query(
                _RECORD_SQL + " WHERE u.BookingState > 0 ORDER BY u.BookId, u.BookingState")
        except DatabaseError:
            return []
        return [CirculationRecord.from_row(row) for row in rows]

    def get_book_status(self, book_id: str) -> dict[str, Any] | None:
        """Detailed book information with its current circulation status."""
        book: Book | None = book_service.get_book_by_id(book_id)
        if book is None:
            return None
        try:
            rows = db_manager.execute_query(
                _RECORD_SQL + " WHERE u.BookId = ? ORDER BY u.BorrowTime, u.RecordId", (book.bookId,))
        except DatabaseError:
            return None
        records = [CirculationRecord.from_row(row) for row in rows]
        return {
            "book": book,
            "borrowed": [r for r in records if r.borrowState],
            "reserved": [r for r in records if r.bookingState > 0 and not r.borrowState],
            "history_count": sum(1 for r in records if not r.borrowState and r.bookingState == 0),
        }

    def count_active_loans(self) -> int:
        try:
            return db_manager.execute_query("SELECT COUNT(*) AS c FROM user_book WHERE BorrowState = 1")[0]["c"]
        except DatabaseError:
            return 0

    def count_reservations(self) -> int:
        try:
            return db_manager.execute_query("SELECT COUNT(*) AS c FROM user_book WHERE BookingState > 0")[0]["c"]
        except DatabaseError:
            return 0

    def circulation_frequency(self) -> list[dict[str, Any]]:
        """Number of loans per book, sorted by frequency (descending)."""
        try:
            return db_manager.execute_query(
                "SELECT b.BookId AS bookId, b.BookName AS title, COUNT(u.RecordId) AS count "
                "FROM book b LEFT JOIN user_book u ON u.BookId = b.BookId AND u.BookingState = 0 "
                "GROUP BY b.BookId, b.BookName ORDER BY count DESC, b.BookName"
            )
        except DatabaseError:
            return []


borrow_service = BorrowService()
