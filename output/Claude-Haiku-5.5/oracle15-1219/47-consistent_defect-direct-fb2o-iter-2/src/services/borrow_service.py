"""Circulation service: borrowing, returning, reservations and loan queries."""

import datetime

from config.settings import (
    ADMIN_BORROW_LIMIT,
    LOAN_PERIOD_DAYS,
    MAX_COPIES_PER_USER_PER_BOOK,
    REGULAR_BORROW_LIMIT,
)
from services.auth_service import auth_service
from services.book_service import book_service
from utils.database import DatabaseError, db_manager
from utils.logger import get_actor, log_operation, log_system_event
from utils.validators import validator


def today_str():
    return datetime.date.today().isoformat()


def due_date_for(borrow_time):
    try:
        start = datetime.date.fromisoformat(str(borrow_time)[:10])
    except ValueError:
        return None
    return (start + datetime.timedelta(days=LOAN_PERIOD_DAYS)).isoformat()


def is_overdue(borrow_time):
    due = due_date_for(borrow_time)
    return due is not None and today_str() > due


def _loan_dict(row):
    return {
        "student_id": row["StudentId"],
        "name": row.get("Name") or "-",
        "book_id": row.get("BookId") or "-",
        "book_name": row.get("BookName") or "-",
        "borrow_time": row["BorrowTime"],
        "due_date": due_date_for(row["BorrowTime"]) or "-",
        "overdue": "Yes" if is_overdue(row["BorrowTime"]) else "No",
    }


def _record_dict(row):
    borrowed = row["BorrowState"] == 1
    return {
        "record_id": row["RecordId"],
        "book_id": row["BookId"],
        "book_name": row.get("BookName") or "-",
        "borrow_time": row["BorrowTime"],
        "return_time": row["ReturnTime"] or "-",
        "reserved_on": row["BorrowTime"],
        "due_date": (due_date_for(row["BorrowTime"]) or "-") if borrowed else "-",
        "overdue": ("Yes" if is_overdue(row["BorrowTime"]) else "No") if borrowed else "-",
        "queue": row["BookingState"],
    }


class BorrowService:
    @staticmethod
    def _delete_reservation(tx, record_id, position, book_id):
        """Remove a reservation row, shift later queue positions and fix the reservation count."""
        tx.update("DELETE FROM user_book WHERE RecordId = ?", (record_id,))
        tx.update(
            "UPDATE user_book SET BookingState = BookingState - 1 "
            "WHERE BookId = ? AND BorrowState = 0 AND BookingState > ?",
            (book_id, position),
        )
        tx.update("UPDATE book SET NumBookinged = MAX(NumBookinged - 1, 0) WHERE BookId = ?", (book_id,))

    @staticmethod
    def _clean_ids(student_id, book_id):
        return str(student_id or "").strip(), str(book_id or "").strip()

    def borrow_book(self, student_id, book_id):
        # Authentication: unauthenticated users cannot access borrowing (section 4.1.2).
        logged_in = auth_service.current_user
        if logged_in is None:
            return False, "You must log in before borrowing books."
        sid, bid = self._clean_ids(student_id, book_id)
        ok, message = validator.validate_student_id(sid)
        if not ok:
            return False, message
        if not logged_in.is_admin and logged_in.student_id != sid:
            return False, "You can only borrow books under your own student ID."
        if not bid:
            return False, "Book ID cannot be empty."
        today = today_str()
        try:
            with db_manager.transaction() as tx:
                user = tx.one("SELECT StudentId, Name, IsAdmin FROM user WHERE StudentId = ?", (sid,))
                if user is None:
                    return False, f"Student ID '{sid}' is not registered. Borrowing is not allowed."
                book = tx.one("SELECT * FROM book WHERE BookId = ?", (bid,))
                if book is None:
                    return False, f"Book '{bid}' does not exist."
                # Duplicate borrowing check (before inventory so the correct prompt is shown).
                same = tx.one(
                    "SELECT COUNT(*) AS n FROM user_book WHERE StudentId = ? AND BookId = ? AND BorrowState = 1",
                    (sid, bid),
                )["n"]
                if same >= MAX_COPIES_PER_USER_PER_BOOK:
                    return False, (
                        f"This book has already been borrowed by you ({same} copy). "
                        "The same book cannot be borrowed twice by the same user."
                    )
                # Inventory check.
                if book["NumCanBorrow"] <= 0:
                    return False, (
                        f"Insufficient stock: '{book['BookName']}' has no available copies. "
                        "You can reserve it instead."
                    )
                # Borrowing limit check.
                limit = ADMIN_BORROW_LIMIT if user["IsAdmin"] else REGULAR_BORROW_LIMIT
                total = tx.one(
                    "SELECT COUNT(*) AS n FROM user_book WHERE StudentId = ? AND BorrowState = 1", (sid,)
                )["n"]
                if total >= limit:
                    return False, f"Borrowing limit reached ({limit} books). Please return a book first."
                tx.update(
                    "INSERT INTO user_book (StudentId, BookId, BorrowTime, ReturnTime, BorrowState, BookingState) "
                    "VALUES (?, ?, ?, NULL, 1, 0)",
                    (sid, bid, today),
                )
                tx.update(
                    "UPDATE book SET NumCanBorrow = NumCanBorrow - 1, UpdateTime = CURRENT_TIMESTAMP WHERE BookId = ?",
                    (bid,),
                )
                pending = tx.one(
                    "SELECT RecordId, BookingState FROM user_book "
                    "WHERE StudentId = ? AND BookId = ? AND BorrowState = 0 AND BookingState > 0",
                    (sid, bid),
                )
                if pending is not None:
                    self._delete_reservation(tx, pending["RecordId"], pending["BookingState"], bid)
                remaining = book["NumCanBorrow"] - 1
                title = book["BookName"]
        except DatabaseError as exc:
            return False, str(exc)
        log_operation("borrow_book", sid, f"book_id={bid}, borrow_time={today}")
        return True, (
            f"Borrow successful! '{title}' (ID: {bid}) borrowed on {today}. "
            f"Due date: {due_date_for(today)}. Remaining available copies: {remaining}."
        )

    def return_book(self, student_id, book_id):
        sid, bid = self._clean_ids(student_id, book_id)
        if not sid or not bid:
            return False, "Student ID and book ID are required."
        try:
            with db_manager.transaction() as tx:
                record = tx.one(
                    "SELECT RecordId, BorrowTime FROM user_book "
                    "WHERE StudentId = ? AND BookId = ? AND BorrowState = 1 ORDER BY RecordId LIMIT 1",
                    (sid, bid),
                )
                if record is None:
                    return False, "No active loan of this book was found for this student ID."
                book = tx.one("SELECT BookName, NumStorage, NumCanBorrow FROM book WHERE BookId = ?", (bid,))
                if book is None:
                    return False, f"Book '{bid}' does not exist."
                return_date = max(today_str(), record["BorrowTime"])
                tx.update(
                    "UPDATE user_book SET BorrowState = 0, ReturnTime = ?, UpdateTime = CURRENT_TIMESTAMP "
                    "WHERE RecordId = ?",
                    (return_date, record["RecordId"]),
                )
                new_available = min(book["NumCanBorrow"] + 1, book["NumStorage"])
                tx.update(
                    "UPDATE book SET NumCanBorrow = ?, UpdateTime = CURRENT_TIMESTAMP WHERE BookId = ?",
                    (new_available, bid),
                )
                next_in_line = tx.one(
                    "SELECT StudentId FROM user_book WHERE BookId = ? AND BorrowState = 0 AND BookingState > 0 "
                    "ORDER BY BookingState LIMIT 1",
                    (bid,),
                )
                title = book["BookName"]
        except DatabaseError as exc:
            return False, str(exc)
        notice = ""
        if next_in_line is not None:
            notice = (
                f" Reservation queue: student {next_in_line['StudentId']} has been notified that the book is available."
            )
            log_system_event("reservation_notify", f"book={bid}, student={next_in_line['StudentId']}")
        log_operation("return_book", sid, f"book_id={bid}, return_time={return_date}")
        return True, (
            f"Return successful! '{title}' returned on {return_date}. "
            f"Available copies now: {new_available}.{notice}"
        )

    def reserve_book(self, student_id, book_id):
        sid, bid = self._clean_ids(student_id, book_id)
        ok, message = validator.validate_student_id(sid)
        if not ok:
            return False, message
        if not bid:
            return False, "Book ID cannot be empty."
        today = today_str()
        try:
            with db_manager.transaction() as tx:
                user = tx.one("SELECT StudentId FROM user WHERE StudentId = ?", (sid,))
                if user is None:
                    return False, f"Student ID '{sid}' is not registered."
                book = tx.one("SELECT * FROM book WHERE BookId = ?", (bid,))
                if book is None:
                    return False, f"Book '{bid}' does not exist."
                if book["NumCanBorrow"] > 0:
                    return False, "The book is currently available. Please borrow it directly instead of reserving."
                if book["NumStorage"] <= 0:
                    return False, "This book has no stock in the library, so it cannot be reserved."
                existing = tx.one(
                    "SELECT BookingState FROM user_book "
                    "WHERE StudentId = ? AND BookId = ? AND BorrowState = 0 AND BookingState > 0",
                    (sid, bid),
                )
                if existing is not None:
                    return False, f"You already have a reservation for this book (queue number {existing['BookingState']})."
                if book["NumBookinged"] >= book["NumStorage"]:
                    return False, "The reservation queue is full for this book."
                position = book["NumBookinged"] + 1
                tx.update(
                    "INSERT INTO user_book (StudentId, BookId, BorrowTime, ReturnTime, BorrowState, BookingState) "
                    "VALUES (?, ?, ?, NULL, 0, ?)",
                    (sid, bid, today, position),
                )
                tx.update(
                    "UPDATE book SET NumBookinged = NumBookinged + 1, UpdateTime = CURRENT_TIMESTAMP WHERE BookId = ?",
                    (bid,),
                )
                title = book["BookName"]
        except DatabaseError as exc:
            return False, str(exc)
        log_operation("reserve_book", sid, f"book_id={bid}, queue={position}")
        return True, (
            f"Reservation successful! '{title}' (ID: {bid}). Your queue number is {position}. "
            "You will be notified when a copy is returned."
        )

    def cancel_reservation(self, student_id, book_id):
        sid, bid = self._clean_ids(student_id, book_id)
        try:
            with db_manager.transaction() as tx:
                existing = tx.one(
                    "SELECT RecordId, BookingState FROM user_book "
                    "WHERE StudentId = ? AND BookId = ? AND BorrowState = 0 AND BookingState > 0",
                    (sid, bid),
                )
                if existing is None:
                    return False, "No reservation was found for this student and book."
                self._delete_reservation(tx, existing["RecordId"], existing["BookingState"], bid)
        except DatabaseError as exc:
            return False, str(exc)
        log_operation("cancel_reservation", sid, f"book_id={bid}")
        return True, "Reservation cancelled."

    def get_user_circulation(self, student_id):
        """Return {'borrowed': [...], 'reserved': [...], 'history': [...]} or None on failure."""
        sid = str(student_id or "").strip()
        try:
            rows = db_manager.execute_query(
                "SELECT r.RecordId, r.BookId, r.BorrowTime, r.ReturnTime, r.BorrowState, r.BookingState, "
                "b.BookName FROM user_book r LEFT JOIN book b ON b.BookId = r.BookId "
                "WHERE r.StudentId = ? ORDER BY r.RecordId DESC",
                (sid,),
            )
        except DatabaseError:
            return None
        result = {"borrowed": [], "reserved": [], "history": []}
        for row in rows:
            item = _record_dict(row)
            if row["BorrowState"] == 1:
                result["borrowed"].append(item)
            elif row["BookingState"] > 0:
                result["reserved"].append(item)
            else:
                result["history"].append(item)
        return result

    def get_book_status(self, book_id):
        """Return book details with active loans and the reservation queue, or None."""
        bid = str(book_id or "").strip()
        book = book_service.get_book_by_id(bid)
        if book is None:
            return None
        try:
            loans = db_manager.execute_query(
                "SELECT r.StudentId, u.Name, r.BorrowTime FROM user_book r "
                "LEFT JOIN user u ON u.StudentId = r.StudentId "
                "WHERE r.BookId = ? AND r.BorrowState = 1 ORDER BY r.BorrowTime",
                (bid,),
            )
            queue_rows = db_manager.execute_query(
                "SELECT r.StudentId, u.Name, r.BookingState, r.BorrowTime FROM user_book r "
                "LEFT JOIN user u ON u.StudentId = r.StudentId "
                "WHERE r.BookId = ? AND r.BorrowState = 0 AND r.BookingState > 0 ORDER BY r.BookingState",
                (bid,),
            )
        except DatabaseError:
            return None
        reservations = [
            {
                "queue": row["BookingState"],
                "student_id": row["StudentId"],
                "name": row["Name"] or "-",
                "reserved_on": row["BorrowTime"],
            }
            for row in queue_rows
        ]
        return {
            "book": book,
            "active_loans": [_loan_dict(row) for row in loans],
            "reservations": reservations,
        }

    def get_all_active_loans(self):
        try:
            rows = db_manager.execute_query(
                "SELECT r.StudentId, u.Name, r.BookId, b.BookName, r.BorrowTime FROM user_book r "
                "LEFT JOIN user u ON u.StudentId = r.StudentId "
                "LEFT JOIN book b ON b.BookId = r.BookId "
                "WHERE r.BorrowState = 1 ORDER BY r.BorrowTime, r.RecordId"
            )
        except DatabaseError:
            return []
        return [_loan_dict(row) for row in rows]

    def count_active_loans(self):
        try:
            rows = db_manager.execute_query("SELECT COUNT(*) AS n FROM user_book WHERE BorrowState = 1")
        except DatabaseError:
            return 0
        return int(rows[0]["n"]) if rows else 0

    def count_active_reservations(self):
        try:
            rows = db_manager.execute_query(
                "SELECT COUNT(*) AS n FROM user_book WHERE BorrowState = 0 AND BookingState > 0"
            )
        except DatabaseError:
            return 0
        return int(rows[0]["n"]) if rows else 0


borrow_service = BorrowService()
