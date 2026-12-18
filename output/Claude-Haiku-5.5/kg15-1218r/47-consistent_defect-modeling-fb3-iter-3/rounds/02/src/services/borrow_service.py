"""Circulation services: borrowing, returning, reservations and loan history."""

from datetime import date, timedelta

from config.settings import (
    BORROW_LIMIT_ADMIN,
    BORROW_LIMIT_USER,
    LOAN_PERIOD_DAYS,
    MAX_COPIES_PER_USER_PER_BOOK,
)
from services.common import ServiceRejected, clean, current_operator
from utils.database import DatabaseError, db_manager
from utils.logger import log_operation, log_system_event
from utils.validators import validator

DB_FAILURE = "The operation failed because of a database error. Please try again."
AUTH_REQUIRED = (
    "Authentication failed: the student ID was not found. "
    "Please register and log in before borrowing."
)


def _due_date(borrow_time):
    return date.fromisoformat(borrow_time) + timedelta(days=LOAN_PERIOD_DAYS)


class BorrowService:
    # ----- helpers --------------------------------------------------------------

    def _one(self, sql, params=()):
        rows = db_manager.execute_query(sql, params)
        return rows[0] if rows else None

    def _count(self, sql, params=()):
        row = self._one(sql, params)
        return int(row["c"]) if row else 0

    def _load_user(self, student_id):
        return self._one("SELECT * FROM user WHERE StudentId = ?", (student_id,))

    def _load_book(self, book_id):
        return self._one("SELECT * FROM book WHERE BookId = ?", (book_id,))

    def _find_reservation(self, student_id, book_id):
        return self._one(
            "SELECT * FROM user_book WHERE StudentId = ? AND BookId = ? AND BookingState > 0",
            (student_id, book_id),
        )

    def _remove_reservation(self, reservation):
        """Delete a reservation row, renumber the queue and release the reserved slot."""
        position = int(reservation["BookingState"])
        book_id = reservation["BookId"]
        db_manager.execute_update("DELETE FROM user_book WHERE RecordId = ?", (reservation["RecordId"],))
        db_manager.execute_update(
            "UPDATE user_book SET BookingState = BookingState - 1, UpdateTime = CURRENT_TIMESTAMP "
            "WHERE BookId = ? AND BookingState > ?",
            (book_id, position),
        )
        db_manager.execute_update(
            "UPDATE book SET NumBookinged = CASE WHEN NumBookinged > 0 THEN NumBookinged - 1 ELSE 0 END, "
            "UpdateTime = CURRENT_TIMESTAMP WHERE BookId = ?",
            (book_id,),
        )

    # ----- borrowing ------------------------------------------------------------

    def borrow_book(self, student_id, book_id):
        sid = clean(student_id)
        bid = clean(book_id)
        if not sid:
            return False, AUTH_REQUIRED
        ok, err = validator.validate_student_id(sid)
        if not ok:
            return False, err
        ok, err = validator.validate_book_id(bid)
        if not ok:
            return False, err
        try:
            with db_manager.transaction():
                user = self._load_user(sid)
                if user is None:
                    raise ServiceRejected(AUTH_REQUIRED)
                book = self._load_book(bid)
                if book is None:
                    raise ServiceRejected("Book ID not found.")
                title = book["BookName"]

                # Duplicate borrowing check (before stock, so the rule is reported correctly)
                own_copies = self._count(
                    "SELECT COUNT(*) AS c FROM user_book WHERE StudentId = ? AND BookId = ? AND BorrowState = 1",
                    (sid, bid),
                )
                if own_copies >= MAX_COPIES_PER_USER_PER_BOOK:
                    raise ServiceRejected(
                        f"'{title}' is already borrowed by the current user "
                        f"({own_copies} copies held; maximum {MAX_COPIES_PER_USER_PER_BOOK} per user).")

                # Borrowing limit check
                is_admin = int(user["IsAdmin"] or 0) == 1
                limit = BORROW_LIMIT_ADMIN if is_admin else BORROW_LIMIT_USER
                total = self._count(
                    "SELECT COUNT(*) AS c FROM user_book WHERE StudentId = ? AND BorrowState = 1", (sid,))
                if total >= limit:
                    raise ServiceRejected(f"Borrowing limit reached: you may hold at most {limit} books.")

                # Inventory check
                if int(book["NumCanBorrow"]) <= 0:
                    raise ServiceRejected(
                        f"Insufficient stock: '{title}' has no copies available. You can reserve it instead.")

                reservation = self._find_reservation(sid, bid)
                if reservation is not None:
                    self._remove_reservation(reservation)
                today = date.today()
                db_manager.execute_update(
                    "INSERT INTO user_book (StudentId, BookId, BorrowTime, ReturnTime, BorrowState, BookingState, "
                    "CreateTime, UpdateTime) VALUES (?, ?, ?, NULL, 1, 0, CURRENT_TIMESTAMP, CURRENT_TIMESTAMP)",
                    (sid, bid, today.isoformat()),
                )
                updated = db_manager.execute_update(
                    "UPDATE book SET NumCanBorrow = NumCanBorrow - 1, UpdateTime = CURRENT_TIMESTAMP "
                    "WHERE BookId = ? AND NumCanBorrow > 0",
                    (bid,),
                )
                if updated != 1:
                    raise ServiceRejected("Insufficient stock: the book was just borrowed by someone else.")
                due = today + timedelta(days=LOAN_PERIOD_DAYS)
        except ServiceRejected as exc:
            return False, str(exc)
        except DatabaseError:
            return False, DB_FAILURE
        log_operation("borrow_book", sid, f"Borrowed book {bid} '{title}'")
        return True, f"Borrow successful! '{title}' (ID: {bid}) borrowed on {today}. Due date: {due}."

    def return_book(self, student_id, book_id):
        sid = clean(student_id)
        bid = clean(book_id)
        ok, err = validator.validate_student_id(sid)
        if not ok:
            return False, err
        ok, err = validator.validate_book_id(bid)
        if not ok:
            return False, err
        notice = ""
        late = ""
        try:
            with db_manager.transaction():
                loan = self._one(
                    "SELECT * FROM user_book WHERE StudentId = ? AND BookId = ? AND BorrowState = 1 "
                    "ORDER BY BorrowTime, RecordId LIMIT 1",
                    (sid, bid),
                )
                if loan is None:
                    raise ServiceRejected("No active loan of this book was found for this student ID.")
                book = self._load_book(bid)
                if book is None:
                    raise ServiceRejected("Book ID not found.")
                title = book["BookName"]
                today = date.today()
                db_manager.execute_update(
                    "UPDATE user_book SET BorrowState = 0, ReturnTime = ?, UpdateTime = CURRENT_TIMESTAMP "
                    "WHERE RecordId = ?",
                    (today.isoformat(), loan["RecordId"]),
                )
                db_manager.execute_update(
                    "UPDATE book SET NumCanBorrow = CASE WHEN NumCanBorrow < NumStorage "
                    "THEN NumCanBorrow + 1 ELSE NumCanBorrow END, UpdateTime = CURRENT_TIMESTAMP WHERE BookId = ?",
                    (bid,),
                )
                first = self._one(
                    "SELECT StudentId, BookingState FROM user_book WHERE BookId = ? AND BookingState > 0 "
                    "ORDER BY BookingState LIMIT 1",
                    (bid,),
                )
                held_days = (today - date.fromisoformat(loan["BorrowTime"])).days
                if held_days > LOAN_PERIOD_DAYS:
                    late = f" The return is {held_days - LOAN_PERIOD_DAYS} day(s) overdue."
                if first is not None:
                    notice = (f" Reservation notice: student {first['StudentId']} is first in the queue "
                              f"for this book and has been notified.")
        except ServiceRejected as exc:
            return False, str(exc)
        except DatabaseError:
            return False, DB_FAILURE
        log_operation("return_book", sid, f"Returned book {bid} '{title}'")
        if notice:
            log_system_event("reservation_notice", f"Book {bid} returned; queue head notified")
        return True, f"Return successful! '{title}' was returned on {today}.{late}{notice}"

    # ----- reservations ---------------------------------------------------------

    def reserve_book(self, student_id, book_id):
        sid = clean(student_id)
        bid = clean(book_id)
        ok, err = validator.validate_student_id(sid)
        if not ok:
            return False, err
        ok, err = validator.validate_book_id(bid)
        if not ok:
            return False, err
        try:
            with db_manager.transaction():
                if self._load_user(sid) is None:
                    raise ServiceRejected("Student ID not found. Please register first.")
                book = self._load_book(bid)
                if book is None:
                    raise ServiceRejected("Book ID not found.")
                title = book["BookName"]
                if int(book["NumCanBorrow"]) > 0:
                    raise ServiceRejected(
                        f"'{title}' is currently available. Please borrow it directly instead of reserving.")
                existing = self._find_reservation(sid, bid)
                if existing is not None:
                    raise ServiceRejected(
                        f"You are already in the reservation queue for this book "
                        f"(queue number {existing['BookingState']}).")
                booked = int(book["NumBookinged"])
                stock = int(book["NumStorage"])
                if booked >= stock:
                    raise ServiceRejected("The reservation queue for this book is full.")
                position = booked + 1
                db_manager.execute_update(
                    "INSERT INTO user_book (StudentId, BookId, BorrowTime, ReturnTime, BorrowState, BookingState, "
                    "CreateTime, UpdateTime) VALUES (?, ?, ?, NULL, 0, ?, CURRENT_TIMESTAMP, CURRENT_TIMESTAMP)",
                    (sid, bid, date.today().isoformat(), position),
                )
                db_manager.execute_update(
                    "UPDATE book SET NumBookinged = NumBookinged + 1, UpdateTime = CURRENT_TIMESTAMP WHERE BookId = ?",
                    (bid,),
                )
        except ServiceRejected as exc:
            return False, str(exc)
        except DatabaseError:
            return False, DB_FAILURE
        log_operation("reserve_book", sid, f"Reserved book {bid} at queue position {position}")
        return True, f"Reservation successful! '{title}' is reserved for you. Your queue number is {position}."

    def cancel_reservation(self, student_id, book_id):
        sid = clean(student_id)
        bid = clean(book_id)
        try:
            with db_manager.transaction():
                reservation = self._find_reservation(sid, bid)
                if reservation is None:
                    raise ServiceRejected("No reservation was found for this student ID and book.")
                self._remove_reservation(reservation)
        except ServiceRejected as exc:
            return False, str(exc)
        except DatabaseError:
            return False, DB_FAILURE
        log_operation("cancel_reservation", sid, f"Cancelled reservation for book {bid}")
        return True, "Reservation cancelled. The remaining queue positions have been updated."

    # ----- queries --------------------------------------------------------------

    def get_user_history(self, student_id):
        """Return {'current': [...], 'past': [...], 'reservations': [...]} for a student."""
        sid = clean(student_id)
        result = {"current": [], "past": [], "reservations": []}
        try:
            rows = db_manager.execute_query(
                "SELECT r.RecordId, r.BookId, r.BorrowTime, r.ReturnTime, r.BorrowState, r.BookingState, "
                "b.BookName AS title FROM user_book r LEFT JOIN book b ON b.BookId = r.BookId "
                "WHERE r.StudentId = ? ORDER BY r.BorrowTime DESC, r.RecordId DESC",
                (sid,),
            )
        except DatabaseError:
            return result
        today = date.today()
        for row in rows:
            entry = {
                "book_id": row["BookId"],
                "title": row["title"] or "-",
                "borrow_time": row["BorrowTime"],
                "return_time": row["ReturnTime"],
            }
            if int(row["BookingState"] or 0) > 0:
                entry["queue_number"] = int(row["BookingState"])
                result["reservations"].append(entry)
            elif int(row["BorrowState"] or 0) == 1:
                due = _due_date(row["BorrowTime"])
                entry["due_date"] = due.isoformat()
                entry["overdue"] = today > due
                result["current"].append(entry)
            else:
                result["past"].append(entry)
        return result

    def list_active_loans(self):
        try:
            rows = db_manager.execute_query(
                "SELECT r.RecordId, r.StudentId, r.BookId, r.BorrowTime, u.Name AS student_name, "
                "b.BookName AS title FROM user_book r "
                "JOIN user u ON u.StudentId = r.StudentId JOIN book b ON b.BookId = r.BookId "
                "WHERE r.BorrowState = 1 ORDER BY r.BorrowTime, r.RecordId"
            )
        except DatabaseError:
            return []
        today = date.today()
        result = []
        for row in rows:
            due = _due_date(row["BorrowTime"])
            item = dict(row)
            item["due_date"] = due.isoformat()
            item["overdue"] = today > due
            result.append(item)
        return result

    def list_overdue_loans(self):
        return [item for item in self.list_active_loans() if item["overdue"]]

    def list_reservations(self):
        try:
            rows = db_manager.execute_query(
                "SELECT r.StudentId, r.BookId, r.BookingState AS queue_number, r.BorrowTime AS requested, "
                "u.Name AS student_name, b.BookName AS title FROM user_book r "
                "JOIN user u ON u.StudentId = r.StudentId JOIN book b ON b.BookId = r.BookId "
                "WHERE r.BookingState > 0 ORDER BY r.BookId, r.BookingState"
            )
        except DatabaseError:
            return []
        return [dict(row) for row in rows]


borrow_service = BorrowService()
